from __future__ import annotations

import asyncio
import inspect
import traceback
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from realui.compiler import compile_document
from realui.logger import log_error, log_warn, log_info
from realui.formatter import format_file
from realui.parser import RealUISyntaxError, parse_file
from realui.reloader import watch_ui_file, push_ui_update
from realui.session import Session, SessionManager

# Chemin vers le runtime client JavaScript embarqué dans le package
STATIC_DIR = Path(__file__).parent / "static"
CLIENT_JS_PATH = STATIC_DIR / "realui.js"

ActionHandler = Callable[[Session], Awaitable[Any] | Any]


def create_asgi_app(
    ui_file: Path,
    actions: dict[str, ActionHandler],
    sessions: SessionManager,
    title: str = "Real UI",
    dev_mode: bool = True,
) -> Starlette:
    """
    Construit l'application ASGI Starlette prête pour le mode autonome
    ou le montage dans un backend existant (FastAPI, Starlette, Django ASGI).
    """
    cached_html: str | None = None
    client_js_source = CLIENT_JS_PATH.read_text(encoding="utf-8")

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        """Démarre la surveillance .realui en mode dev et l'arrête proprement à la fermeture."""
        watcher_task: asyncio.Task[None] | None = None
        if dev_mode:
            watcher_task = asyncio.create_task(watch_ui_file(ui_file, sessions))
        try:
            yield
        finally:
            if watcher_task is not None:
                watcher_task.cancel()
                try:
                    await watcher_task
                except asyncio.CancelledError:
                    pass

    async def index(request: Request) -> HTMLResponse:
        """Sert la page HTML compilée (ou l'overlay d'erreur relié au WebSocket)."""
        nonlocal cached_html
        screen = request.query_params.get("screen")

        if dev_mode or cached_html is None or screen is not None:
            try:
                doc = parse_file(ui_file)
                rendered = compile_document(
                    doc,
                    screen_name=screen,
                    page_title=title,
                    dev_mode=dev_mode,
                )
                if not dev_mode and screen is None:
                    cached_html = rendered
                return HTMLResponse(rendered)
            except RealUISyntaxError as err:
                log_error(f"{ui_file.name}:{err.line}:{err.col} — {err.message}")
                # On renvoie quand même realui.js pour que la correction disparaisse sans F5
                error_page = compile_document(
                    None,
                    page_title=f"Erreur — {title}",
                    dev_mode=dev_mode,
                    initial_error=err,
                )
                return HTMLResponse(error_page, status_code=200 if dev_mode else 500)

        return HTMLResponse(cached_html)

    async def serve_client_js(_request: Request) -> Response:
        """Sert le moteur client realui.js depuis les ressources locales embarquées."""
        return Response(
            content=client_js_source,
            media_type="application/javascript; charset=utf-8",
        )

    async def _execute_action(session: Session, action_name: str) -> None:
        """Exécute une action déclarée par @ui.action et capture les erreurs Python."""
        handler = actions.get(action_name)
        if handler is None:
            log_warn(f"Action non enregistrée ignorée : '{action_name}'")
            if dev_mode:
                await session.notify(f"Action inconnue : {action_name}", tone="error")
            return

        try:
            result = handler(session)
            if inspect.isawaitable(result):
                await result
        except Exception as exc:
            tb = traceback.format_exc()
            log_error(f"Exception dans l'action '{action_name}' :\n{tb}")
            if dev_mode:
                await session.send_json(
                    {
                        "type": "hmr_error",
                        "title": f"PYTHON ERROR ({action_name})",
                        "location": f"Action @ui.action : {action_name}",
                        "message": f"{type(exc).__name__}: {exc}",
                    }
                )
            else:
                await session.notify("Une erreur interne est survenue.", tone="error")

    async def websocket_endpoint(websocket: WebSocket) -> None:
        """Gère le cycle de vie d'une session WebSocket isolée par utilisateur."""
        await websocket.accept()
        session = Session(websocket)
        sessions.add(session)
        running_tasks: set[asyncio.Task[None]] = set()

        try:
            while True:
                msg = await websocket.receive_json()
                msg_type = msg.get("type")

                # Réponse du client suite à un appel session.get_value()
                if msg_type == "value_response":
                    req_id = msg.get("request_id")
                    if isinstance(req_id, str):
                        session.resolve_request(req_id, msg.get("value"))

                # Événement utilisateur (clic bouton, etc.) exécuté en tâche concurrente
                # pour ne jamais bloquer la réception des messages value_response
                elif msg_type == "event":
                    action_name = msg.get("action")
                    if isinstance(action_name, str) and action_name:
                        task = asyncio.create_task(_execute_action(session, action_name))
                        running_tasks.add(task)
                        task.add_done_callback(running_tasks.discard)

        except WebSocketDisconnect:
            pass
        finally:
            for task in running_tasks:
                task.cancel()
            sessions.remove(session)

    async def trigger_hmr(_request: Request) -> Response:
        """Force une recompilation instantanée (déclenché par le raccourci clavier 'r')."""
        await push_ui_update(ui_file, sessions, reason="rechargé manuellement (r)")
        return Response(status_code=204)

    async def trigger_fmt(_request: Request) -> Response:
        """Formate le fichier .realui actif sur le disque (déclenché par la touche 'f')."""
        changed = format_file(ui_file)
        if changed:
            log_info(f"{ui_file.name} formaté automatiquement (f)")
        else:
            log_info(f"{ui_file.name} est déjà conforme.")
        return Response(status_code=204)

    async def trigger_shutdown(_request: Request) -> Response:
        """Prévient tous les onglets ouverts que le serveur s'arrête volontairement."""
        await sessions.broadcast_json({"type": "shutdown"})
        return Response(status_code=204)

    routes = [
        Route("/", index),
        Route("/_realui/realui.js", serve_client_js),
        WebSocketRoute("/_realui/ws", websocket_endpoint),
        
    ]
    if dev_mode:
        routes.append(Route("/_realui/hmr-trigger", trigger_hmr, methods=["POST"]))
        routes.append(Route("/_realui/fmt-trigger", trigger_fmt, methods=["POST"]))
        routes.append(Route("/_realui/shutdown", trigger_shutdown, methods=["POST"]))
    
    return Starlette(
        debug=dev_mode,
        lifespan=lifespan,
        routes=routes,
    )
