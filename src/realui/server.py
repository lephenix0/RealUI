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
from starlette.responses import HTMLResponse, Response, FileResponse
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from realui.compiler import compile_document, compile_screen_fragment
from realui.formatter import format_file
from realui.logger import log_error, log_info, log_warn
from realui.parser import Document, RealUISyntaxError, parse_file
from realui.reloader import push_ui_update, watch_ui_file
from realui.session import Session, SessionManager
from realui.design import STATIC_FONTS_DIR

STATIC_DIR = Path(__file__).parent / "static"
CLIENT_JS_PATH = STATIC_DIR / "realui.js"

ActionHandler = Callable[[Session], Awaitable[Any] | Any]


def create_asgi_app(
    ui_file: Path,
    actions: dict[str, ActionHandler],
    sessions: SessionManager,
    shared_state: dict[str, Any] | None = None,
    title: str = "Real UI",
    dev_mode: bool = True,
) -> Starlette:
    """
    Construit l'application ASGI Starlette prête pour le mode autonome
    ou le montage dans un backend existant (FastAPI, Starlette, Django ASGI).
    """
    cached_doc: Document | None = None
    client_js_source = CLIENT_JS_PATH.read_text(encoding="utf-8")
    state_store = shared_state if shared_state is not None else {}

    def _load_doc() -> Document:
        """Charge l'AST (rechargé à chaque requête en dev, mis en cache en production)."""
        nonlocal cached_doc
        if dev_mode or cached_doc is None:
            cached_doc = parse_file(ui_file)
        return cached_doc

    def _build_context(session: Session | None = None) -> dict[str, Any]:
        """Fusionne l'état global (ui.state) avec l'état privé de la session."""
        if session is None:
            return dict(state_store)
        return {**state_store, **session.state}

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        """Démarre la surveillance .realui en mode dev et l'arrête proprement à la fermeture."""
        watcher_task: asyncio.Task[None] | None = None
        if dev_mode:
            watcher_task = asyncio.create_task(
                watch_ui_file(ui_file, sessions, shared_state=state_store)
            )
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
        """Sert la page HTML compilée (SSR initial incluant @for et @if)."""
        requested_screen = request.query_params.get("screen") or None
        try:
            doc = _load_doc()
            default_screen = next(iter(doc.screens), None)
            target_screen = (
                requested_screen if requested_screen in doc.screens else default_screen
            )
            rendered = compile_document(
                doc,
                screen_name=target_screen,
                page_title=title,
                dev_mode=dev_mode,
                context=_build_context(),
            )
            return HTMLResponse(rendered)
        except RealUISyntaxError as err:
            log_error(f"{ui_file.name}:{err.line}:{err.col} — {err.message}")
            error_page = compile_document(
                None,
                page_title=f"Erreur — {title}",
                dev_mode=dev_mode,
                initial_error=err,
            )
            return HTMLResponse(error_page, status_code=200 if dev_mode else 500)

    async def serve_client_js(_request: Request) -> Response:
        """Sert le moteur client realui.js depuis les ressources locales embarquées."""
        return Response(
            content=client_js_source,
            media_type="application/javascript; charset=utf-8",
        )

    user_assets_dir = (ui_file.parent / "assets").resolve()

    async def serve_bundled_font(request: Request) -> Response:
        """Sert les polices .woff2 embarquées avec un cache navigateur permanent."""
        filename = request.path_params.get("filename", "")
        if not filename or Path(filename).name != filename:
            return Response(status_code=404)
        font_path = (STATIC_FONTS_DIR / filename).resolve()
        if not font_path.is_file() or not font_path.is_relative_to(STATIC_FONTS_DIR.resolve()):
            return Response(status_code=404)
        return FileResponse(
            font_path,
            media_type="font/woff2",
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    async def serve_user_asset(request: Request) -> Response:
        """Sert les fichiers locaux du dossier assets/ du projet (polices perso, images)."""
        rel_path = request.path_params.get("filepath", "")
        if not rel_path or not user_assets_dir.exists():
            return Response(status_code=404)
        candidate = (user_assets_dir / rel_path).resolve()
        if not candidate.is_file() or not candidate.is_relative_to(user_assets_dir):
            return Response(status_code=404)
        return FileResponse(
            candidate,
            headers={"Cache-Control": "public, max-age=3600"},
        )

    async def _render_session(session: Session) -> None:
        """Recompile l'écran actif d'une session avec son contexte à jour."""
        doc = _load_doc()
        default_screen = next(iter(doc.screens), None)
        target = (
            session.current_screen
            if session.current_screen in doc.screens
            else default_screen
        )
        session.current_screen = target
        html_fragment, css_text = compile_screen_fragment(
            doc, screen_name=target, context=_build_context(session)
        )
        await session.send_json(
            {
                "type": "render",
                "html": html_fragment,
                "css": css_text,
            }
        )

    async def _navigate_session(
        session: Session, screen_name: str | None, push_history: bool
    ) -> None:
        """Compile l'écran cible avec le contexte de la session et met à jour l'onglet."""
        try:
            doc = _load_doc()
        except RealUISyntaxError as err:
            log_error(f"{ui_file.name}:{err.line}:{err.col} — {err.message}")
            if dev_mode:
                await session.send_json(
                    {
                        "type": "hmr_error",
                        "title": "REAL UI SYNTAX ERROR",
                        "location": f"{err.filename} — ligne {err.line}, colonne {err.col}",
                        "message": err.message,
                    }
                )
            return

        default_screen = next(iter(doc.screens), None)
        target = screen_name or default_screen
        if not target or target not in doc.screens:
            log_warn(f"Navigation ignorée : écran introuvable '{screen_name}'")
            if dev_mode:
                await session.notify(f"Écran introuvable : {screen_name}", tone="error")
            return

        html_fragment, css_text = compile_screen_fragment(
            doc, screen_name=target, context=_build_context(session)
        )
        session.current_screen = target
        await session.send_json(
            {
                "type": "navigate",
                "screen": target,
                "is_default": target == default_screen,
                "push_history": push_history,
                "html": html_fragment,
                "css": css_text,
            }
        )

    async def _execute_action(session: Session, action_name: str, arg: str = "") -> None:
        """Exécute une action déclarée par @ui.action en injectant l'argument du bouton."""
        handler = actions.get(action_name)
        if handler is None:
            log_warn(f"Action non enregistrée ignorée : '{action_name}'")
            if dev_mode:
                await session.notify(f"Action inconnue : {action_name}", tone="error")
            return

        session.arg = arg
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
        initial_screen = websocket.query_params.get("screen") or None

        session: Session

        async def _nav_cb(screen_name: str, push_history: bool) -> None:
            await _navigate_session(session, screen_name, push_history)

        async def _render_cb() -> None:
            await _render_session(session)

        session = Session(
            websocket,
            initial_screen=initial_screen,
            navigate_callback=_nav_cb,
            render_callback=_render_cb,
        )
        sessions.add(session)
        running_tasks: set[asyncio.Task[None]] = set()

        try:
            while True:
                msg = await websocket.receive_json()
                msg_type = msg.get("type")

                if msg_type == "value_response":
                    req_id = msg.get("request_id")
                    if isinstance(req_id, str):
                        session.resolve_request(req_id, msg.get("value"))

                elif msg_type == "navigate":
                    target_screen = msg.get("screen") or None
                    push_history = bool(msg.get("push_history", True))
                    task = asyncio.create_task(
                        _navigate_session(session, target_screen, push_history)
                    )
                    running_tasks.add(task)
                    task.add_done_callback(running_tasks.discard)

                elif msg_type == "event":
                    action_name = msg.get("action")
                    arg = str(msg.get("arg", ""))
                    if isinstance(action_name, str) and action_name:
                        task = asyncio.create_task(
                            _execute_action(session, action_name, arg)
                        )
                        running_tasks.add(task)
                        task.add_done_callback(running_tasks.discard)

        except WebSocketDisconnect:
            pass
        finally:
            for task in running_tasks:
                task.cancel()
            sessions.remove(session)

    async def trigger_hmr(_request: Request) -> Response:
        """Force une recompilation instantanée (déclenché par la touche 'r')."""
        await push_ui_update(
            ui_file,
            sessions,
            shared_state=state_store,
            reason="rechargé manuellement (r)",
        )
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
        Route("/_realui/fonts/{filename:str}", serve_bundled_font),
        Route("/_realui/assets/{filepath:path}", serve_user_asset),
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