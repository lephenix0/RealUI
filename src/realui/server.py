from __future__ import annotations

import asyncio
import inspect
import json
import traceback
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from realui.compiler import compile_document, compile_screen_fragment
from realui.design import STATIC_FONTS_DIR
from realui.formatter import format_file
from realui.logger import log_error, log_info, log_warn
from realui.parser import RealUISyntaxError
from realui.project import RealUIProject, load_project
from realui.reloader import push_ui_update, watch_ui_file
from realui.security import (
    SecurityConfig,
    SlidingWindowRateLimiter,
    build_security_headers,
    check_action_guards,
    find_oversized_field,
    generate_csp_nonce,
    is_origin_allowed,
    is_value_oversized,
    resolve_safe_path,
)
from realui.session import Session, SessionManager

# Ressources statiques embarquées localement dans le package Real UI
STATIC_DIR = Path(__file__).parent / "static"
CLIENT_JS_PATH = STATIC_DIR / "realui.js"
LOGO_SVG_PATH = STATIC_DIR / "logo.svg"

# Signature générique d'une action serveur (`def fn(session)` ou `def fn(session, arg)`)
ActionHandler = Callable[..., Awaitable[Any] | Any]


def _all_screen_names(project: RealUIProject) -> set[str]:
    """Retourne l'ensemble des noms d'écrans connus (valides ou en erreur isolée)."""
    return set(project.screens.keys()) | set(project.screen_errors.keys())


def _resolve_target_screen(
    project: RealUIProject, requested: str | None
) -> str | None:
    """Choisit l'écran demandé s'il existe (ou est en erreur isolée), sinon l'écran par défaut."""
    if requested and requested in _all_screen_names(project):
        return requested
    return project.default_screen


def _sanitize_base_path(raw: str | None) -> str:
    """
    Valide et normalise le `root_path` ASGI (ex: `"/admin"`).
    Rejette tout schéma externe, double slash ou caractère de contrôle.
    """
    cleaned = str(raw or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if (
        not cleaned.startswith("/")
        or cleaned.startswith("//")
        or "://" in cleaned
        or "\\" in cleaned
        or any(ch in cleaned for ch in ('"', "'", "<", ">", "\r", "\n"))
    ):
        return ""
    return cleaned


def create_asgi_app(
    ui_file: Path,
    actions: dict[str, ActionHandler],
    sessions: SessionManager,
    shared_state: dict[str, Any] | None = None,
    on_connect_handlers: list[ActionHandler] | None = None,
    title: str = "Real UI",
    dev_mode: bool = True,
    security_config: SecurityConfig | None = None,
    global_guards: list[Callable[..., Any]] | None = None,
    action_guards: dict[str, list[Callable[..., Any]]] | None = None,
    fallback_action: Callable[[Session, str], Awaitable[Any] | Any] | None = None,
    theme_overrides: dict[str, Any] | None = None,
) -> Starlette:
    """
    Construit l'application ASGI Starlette prête pour le mode autonome
    ou le montage dans un serveur ASGI existant.
    Supporte aussi bien un fichier `.realui` unique qu'un dossier modulaire `ui/`.
    """
    cached_doc: RealUIProject | None = None
    client_js_source = CLIENT_JS_PATH.read_text(encoding="utf-8")
    state_store = shared_state if shared_state is not None else {}
    connect_callbacks = list(on_connect_handlers or [])
    security = security_config or SecurityConfig()
    app_global_guards = list(global_guards or [])
    app_action_guards: dict[str, list[Callable[..., Any]]] = {
        name: list(guards) for name, guards in (action_guards or {}).items()
    }
    overrides = dict(theme_overrides or {})
    rate_limiter = SlidingWindowRateLimiter(
        max_events=security.rate_limit_max_events,
        window_seconds=security.rate_limit_window_seconds,
    )
    ip_rate_limiter = SlidingWindowRateLimiter(
        max_events=max(1, security.rate_limit_max_events * 4),
        window_seconds=security.rate_limit_window_seconds,
    )

    def _purge_expired_sessions() -> None:
        """Nettoie les sessions expirées et leurs compteurs de rate limiting."""
        for expired_id in sessions.purge_expired(security.session_resume_ttl_seconds):
            rate_limiter.clear(expired_id)

    def _static_headers(extra: dict[str, str] | None = None) -> dict[str, str]:
        """Retourne les en-têtes de sécurité de base pour les ressources statiques."""
        headers = build_security_headers(security)
        if extra:
            headers.update(extra)
        return headers

    def _load_doc() -> RealUIProject:
        """
        Charge le projet Real UI (rechargé à chaque requête en dev, mis en cache en prod)
        et applique en mémoire d'éventuelles surcharges de thème (`theme_overrides`).
        """
        nonlocal cached_doc
        if dev_mode or cached_doc is None:
            cached_doc = load_project(ui_file)
            if overrides:
                cached_doc.theme = {**cached_doc.theme, **overrides}
        return cached_doc

    def _build_context(session: Session | None = None) -> dict[str, Any]:
        """Fusionne l'état global (`ui.state`) avec l'état privé de la session."""
        if session is None:
            return dict(state_store)
        return {**state_store, **session.state}

    async def _periodic_session_cleanup() -> None:
        """Purge périodiquement les sessions déconnectées au-delà du TTL."""
        while True:
            await asyncio.sleep(60.0)
            _purge_expired_sessions()

    @asynccontextmanager
    async def lifespan(_app: Starlette):
        """Démarre la surveillance `.realui` en mode dev et le nettoyage périodique des sessions."""
        _app.state.loop = asyncio.get_running_loop()
        watcher_task: asyncio.Task[None] | None = None
        cleanup_task = asyncio.create_task(_periodic_session_cleanup())
        if dev_mode:
            watcher_task = asyncio.create_task(
                watch_ui_file(
                    ui_file,
                    sessions,
                    shared_state=state_store,
                    theme_overrides=overrides,
                )
            )
        try:
            yield
        finally:
            _app.state.loop = None
            cleanup_task.cancel()
            try:
                await cleanup_task
            except asyncio.CancelledError:
                pass
            if watcher_task is not None:
                watcher_task.cancel()
                try:
                    await watcher_task
                except asyncio.CancelledError:
                    pass

    async def index(request: Request) -> HTMLResponse:
        """Sert la page HTML compilée (SSR initial incluant @for, @if, composants et `root_path`)."""
        requested_screen = request.query_params.get("screen") or None
        base_path = _sanitize_base_path(request.scope.get("root_path"))
        nonce = generate_csp_nonce()
        sec_headers = build_security_headers(security, nonce=nonce)
        try:
            doc = _load_doc()
            # Une erreur globale (ex: theme.realui cassé) affiche l'overlay d'erreur en dev
            if doc.global_errors:
                err = doc.global_errors[0]
                log_error(f"{err.filename}:{err.line}:{err.col} — {err.message}")
                error_page = compile_document(
                    None,
                    page_title=f"Erreur — {title}",
                    dev_mode=dev_mode,
                    initial_error=err,
                    csp_nonce=nonce,
                    base_path=base_path,
                )
                return HTMLResponse(
                    error_page,
                    status_code=200 if dev_mode else 500,
                    headers=sec_headers,
                )

            target_screen = _resolve_target_screen(doc, requested_screen)
            rendered = compile_document(
                doc,
                screen_name=target_screen,
                page_title=title,
                dev_mode=dev_mode,
                context=_build_context(),
                csp_nonce=nonce,
                base_path=base_path,
            )
            return HTMLResponse(rendered, headers=sec_headers)
        except RealUISyntaxError as err:
            log_error(f"{ui_file.name}:{err.line}:{err.col} — {err.message}")
            error_page = compile_document(
                None,
                page_title=f"Erreur — {title}",
                dev_mode=dev_mode,
                initial_error=err,
                csp_nonce=nonce,
                base_path=base_path,
            )
            return HTMLResponse(
                error_page,
                status_code=200 if dev_mode else 500,
                headers=sec_headers,
            )

    async def serve_client_js(_request: Request) -> Response:
        """Sert le moteur client `realui.js` depuis les ressources locales embarquées."""
        return Response(
            content=client_js_source,
            media_type="application/javascript; charset=utf-8",
            headers=_static_headers(),
        )

    async def serve_logo_svg(_request: Request) -> Response:
        """Sert le logo SVG officiel de Real UI avec mise en cache publique."""
        if not LOGO_SVG_PATH.is_file():
            return Response(status_code=404, headers=_static_headers())
        return FileResponse(
            LOGO_SVG_PATH,
            media_type="image/svg+xml",
            headers=_static_headers({"Cache-Control": "public, max-age=86400"}),
        )

    # Cherche le dossier `assets/` dans `ui/assets/` s'il existe, sinon à la racine parente
    user_assets_dir = (
        (ui_file / "assets").resolve()
        if ui_file.is_dir() and (ui_file / "assets").is_dir()
        else (ui_file.parent / "assets").resolve()
    )

    async def serve_bundled_font(request: Request) -> Response:
        """Sert les polices `.woff2` embarquées avec protection anti-Path Traversal."""
        filename = request.path_params.get("filename", "")
        font_path = resolve_safe_path(STATIC_FONTS_DIR, filename)
        if font_path is None:
            return Response(status_code=404, headers=_static_headers())
        return FileResponse(
            font_path,
            media_type="font/woff2",
            headers=_static_headers(
                {"Cache-Control": "public, max-age=31536000, immutable"}
            ),
        )

    async def serve_user_asset(request: Request) -> Response:
        """Sert les fichiers locaux du dossier `assets/` avec protection anti-Path Traversal."""
        rel_path = request.path_params.get("filepath", "")
        if not user_assets_dir.is_dir():
            return Response(status_code=404, headers=_static_headers())
        candidate = resolve_safe_path(user_assets_dir, rel_path)
        if candidate is None:
            return Response(status_code=404, headers=_static_headers())
        return FileResponse(
            candidate,
            headers=_static_headers({"Cache-Control": "public, max-age=3600"}),
        )

    async def _render_session(session: Session, *, base_path: str = "") -> None:
        """Recompile l'écran actif d'une session avec son contexte à jour."""
        doc = _load_doc()
        if doc.global_errors:
            err = doc.global_errors[0]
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

        target = _resolve_target_screen(doc, session.current_screen)
        session.current_screen = target
        html_fragment, css_text = compile_screen_fragment(
            doc, screen_name=target, context=_build_context(session), base_path=base_path
        )
        await session.send_json(
            {
                "type": "render",
                "html": html_fragment,
                "css": css_text,
            }
        )

    async def _navigate_session(
        session: Session,
        screen_name: str | None,
        push_history: bool,
        *,
        base_path: str = "",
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

        if doc.global_errors:
            err = doc.global_errors[0]
            log_error(f"{err.filename}:{err.line}:{err.col} — {err.message}")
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

        known_screens = _all_screen_names(doc)
        target = screen_name or doc.default_screen
        if not target or target not in known_screens:
            log_warn(f"Navigation ignorée : écran introuvable '{screen_name}'")
            if dev_mode:
                await session.notify(f"Écran introuvable : {screen_name}", tone="error")
            return

        session.values.clear()
        session.clear_form_data()
        html_fragment, css_text = compile_screen_fragment(
            doc, screen_name=target, context=_build_context(session), base_path=base_path
        )
        session.current_screen = target
        await session.send_json(
            {
                "type": "navigate",
                "screen": target,
                "is_default": target == doc.default_screen,
                "push_history": push_history,
                "html": html_fragment,
                "css": css_text,
            }
        )

    async def _execute_action(session: Session, action_name: str, arg: str = "") -> None:
        """
        Exécute une action déclarée par `@ui.action` ou `@router.action`
        après vérification de tous les gardes d'autorisation associés.
        Injecte toujours `session.arg`, et transmet aussi `arg` en paramètre si la fonction l'accepte.
        En mode aperçu (`fallback_action`), une action non branchée déclenche le repli propre.
        """
        handler = actions.get(action_name)
        if handler is None:
            if fallback_action is not None:
                session.arg = arg
                try:
                    res = fallback_action(session, action_name)
                    if inspect.isawaitable(res):
                        await res
                except Exception as exc:
                    log_error(f"Exception dans fallback_action '{action_name}' : {exc}")
                return
            log_warn(f"Action non enregistrée ignorée : '{action_name}'")
            if dev_mode:
                await session.notify(f"Action inconnue : {action_name}", tone="error")
            return

        guards = [*app_global_guards, *app_action_guards.get(action_name, [])]
        if guards:
            try:
                allowed = await check_action_guards(guards, session, action_name)
            except Exception as exc:
                tb = traceback.format_exc()
                log_error(f"Exception dans un garde de '{action_name}' :\n{tb}")
                if dev_mode:
                    await session.send_json(
                        {
                            "type": "hmr_error",
                            "title": f"GUARD ERROR ({action_name})",
                            "location": f"Garde @ui.guard : {action_name}",
                            "message": f"{type(exc).__name__}: {exc}",
                        }
                    )
                else:
                    await session.notify("Action non autorisée.", tone="error")
                return

            if not allowed:
                log_warn(f"Action bloquée par un garde : '{action_name}'")
                await session.notify("Action non autorisée.", tone="error")
                return

        session.arg = arg
        try:
            sig = inspect.signature(handler)
            params = list(sig.parameters.values())
            if "arg" in sig.parameters:
                result = handler(session, arg=arg)
            elif len(params) >= 2 or any(
                p.kind == inspect.Parameter.VAR_POSITIONAL for p in params
            ):
                result = handler(session, arg)
            else:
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
        """Gère le cycle de vie sécurisé d'une session WebSocket isolée par utilisateur."""
        origin = websocket.headers.get("origin")
        host = websocket.headers.get("host")
        if not is_origin_allowed(origin, host, security, dev_mode=dev_mode):
            log_warn(f"Connexion WebSocket refusée (Origin non autorisé : {origin!r})")
            await websocket.close(code=1008)
            return

        _purge_expired_sessions()

        initial_screen = websocket.query_params.get("screen") or None
        resume_token = websocket.query_params.get("token") or ""
        ws_base_path = _sanitize_base_path(websocket.scope.get("root_path"))
        resumed = (
            sessions.resume_session(
                resume_token, ttl_seconds=security.session_resume_ttl_seconds
            )
            if resume_token
            else None
        )

        session: Session
        if resumed is not None:
            await websocket.accept()
            session = resumed
            session.attach_websocket(websocket)
            await session.send_json(
                {
                    "type": "session_ready",
                    "token": session.token,
                    "resumed": True,
                    "screen": session.current_screen,
                }
            )
            await _render_session(session, base_path=ws_base_path)
        else:
            if sessions.total_count >= security.max_active_sessions:
                log_warn("Plafond de sessions actives atteint — connexion WS refusée (1013).")
                await websocket.close(code=1013)
                return

            await websocket.accept()

            async def _nav_cb(screen_name: str, push_history: bool) -> None:
                await _navigate_session(
                    session, screen_name, push_history, base_path=ws_base_path
                )

            async def _render_cb() -> None:
                await _render_session(session, base_path=ws_base_path)

            session = Session(
                websocket,
                initial_screen=initial_screen,
                navigate_callback=_nav_cb,
                render_callback=_render_cb,
            )
            sessions.add(session)

            # Exécute les hooks `@ui.on_connect` pour initialiser l'état propre à cette session
            if connect_callbacks:
                try:
                    for hook in connect_callbacks:
                        res = hook(session)
                        if inspect.isawaitable(res):
                            await res
                    await _render_session(session, base_path=ws_base_path)
                except Exception as exc:
                    tb = traceback.format_exc()
                    log_error(f"Exception dans @ui.on_connect :\n{tb}")
                    if dev_mode:
                        await session.send_json(
                            {
                                "type": "hmr_error",
                                "title": "PYTHON ERROR (@ui.on_connect)",
                                "location": "Hook de connexion session",
                                "message": f"{type(exc).__name__}: {exc}",
                            }
                        )

            await session.send_json(
                {
                    "type": "session_ready",
                    "token": session.token,
                    "resumed": False,
                    "screen": session.current_screen,
                }
            )

        running_tasks: set[asyncio.Task[None]] = set()
        client_ip = websocket.client.host if websocket.client else ""

        def _allow_ws_event() -> bool:
            if not rate_limiter.allow(session.id):
                log_warn(f"Rate limit WebSocket dépassé pour la session {session.id}.")
                return False
            if client_ip and not ip_rate_limiter.allow(client_ip):
                log_warn(f"Rate limit WebSocket dépassé pour l'adresse {client_ip}.")
                return False
            return True

        try:
            while True:
                raw = await websocket.receive_text()
                if len(raw.encode("utf-8")) > security.max_ws_message_bytes:
                    log_warn(
                        f"Message WebSocket trop volumineux pour la session {session.id} — fermeture (1009)."
                    )
                    await websocket.close(code=1009)
                    break

                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(msg, dict):
                    continue

                msg_type = msg.get("type")

                if msg_type == "value_response":
                    req_id = msg.get("request_id")
                    if isinstance(req_id, str):
                        val = msg.get("value")
                        if is_value_oversized(val, security.max_field_bytes):
                            log_warn(
                                f"Valeur de champ trop volumineuse ignorée pour la session {session.id}."
                            )
                            await session.notify(
                                "Saisie trop volumineuse (limite dépassée).",
                                tone="error",
                            )
                            session.resolve_request(req_id, "")
                        else:
                            session.resolve_request(req_id, val)

                elif msg_type == "input":
                    if not _allow_ws_event():
                        await session.notify(
                            "Trop de requêtes, veuillez patienter.", tone="error"
                        )
                        continue
                    # Synchronise la valeur d'un contrôle (`select`, `checkbox`, `switch`, `input`)
                    target_id = msg.get("target")
                    val = msg.get("value")
                    if is_value_oversized(val, security.max_field_bytes):
                        log_warn(
                            f"Champ '{target_id}' trop volumineux pour la session {session.id}."
                        )
                        await session.notify(
                            "Saisie trop volumineuse (limite dépassée).",
                            tone="error",
                        )
                        continue
                    if isinstance(target_id, str) and target_id:
                        session.set_input_value(target_id, val)

                elif msg_type == "navigate":
                    if not _allow_ws_event():
                        await session.notify(
                            "Trop de requêtes, veuillez patienter.", tone="error"
                        )
                        continue
                    target_screen = msg.get("screen") or None
                    push_history = bool(msg.get("push_history", True))
                    task = asyncio.create_task(
                        _navigate_session(
                            session, target_screen, push_history, base_path=ws_base_path
                        )
                    )
                    running_tasks.add(task)
                    task.add_done_callback(running_tasks.discard)

                elif msg_type == "event":
                    if not _allow_ws_event():
                        await session.notify(
                            "Trop de requêtes, veuillez patienter.", tone="error"
                        )
                        continue
                    action_name = msg.get("action")
                    raw_arg = msg.get("arg", "")
                    if isinstance(raw_arg, bool):
                        arg = "true" if raw_arg else "false"
                    else:
                        arg = "" if raw_arg is None else str(raw_arg)
                    if is_value_oversized(arg, security.max_field_bytes):
                        log_warn(
                            f"Argument d'action trop volumineux pour la session {session.id}."
                        )
                        await session.notify(
                            "Saisie trop volumineuse (limite dépassée).",
                            tone="error",
                        )
                        continue
                    raw_values = msg.get("values")
                    if isinstance(raw_values, dict):
                        oversized_key = find_oversized_field(
                            raw_values, security.max_field_bytes
                        )
                        if oversized_key is not None:
                            log_warn(
                                f"Champ '{oversized_key}' trop volumineux dans '{action_name}' "
                                f"(session {session.id})."
                            )
                            await session.notify(
                                "Saisie trop volumineuse (limite dépassée).",
                                tone="error",
                            )
                            continue
                        session.apply_form_values(raw_values)
                    else:
                        session.clear_form_data()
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
            sessions.detach(session, websocket=websocket)

    async def _perform_hmr_reload(reason: str = "rechargé manuellement (r)") -> bool:
        """Invalide le cache projet et pousse une recompilation `.realui` aux sessions."""
        nonlocal cached_doc
        cached_doc = None
        return await push_ui_update(
            ui_file,
            sessions,
            shared_state=state_store,
            theme_overrides=overrides,
            reason=reason,
        )

    async def trigger_hmr(_request: Request) -> Response:
        """Force une recompilation instantanée (déclenché par la touche 'r')."""
        await _perform_hmr_reload("rechargé manuellement (r)")
        return Response(status_code=204)

    async def trigger_fmt(_request: Request) -> Response:
        """
        Formate le fichier `.realui` actif ou tous les `.realui` d'un dossier modulaire
        (déclenché par la touche 'f' dans le terminal).
        """
        if ui_file.is_dir():
            files = sorted(ui_file.rglob("*.realui"))
            changed_count = sum(1 for f in files if format_file(f))
            if changed_count:
                log_info(f"{changed_count} fichier(s) de {ui_file.name}/ formaté(s) automatiquement (f)")
            else:
                log_info(f"Tous les fichiers de {ui_file.name}/ sont déjà conformes.")
        else:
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
        Route("/_realui/logo.svg", serve_logo_svg),
        Route("/_realui/fonts/{filename:path}", serve_bundled_font),
        Route("/_realui/assets/{filepath:path}", serve_user_asset),
        Route("/assets/{filepath:path}", serve_user_asset),
        WebSocketRoute("/ws", websocket_endpoint),
        WebSocketRoute("/_realui/ws", websocket_endpoint),
    ]

    if dev_mode:
        routes.append(Route("/_realui/hmr-trigger", trigger_hmr, methods=["POST"]))
        routes.append(Route("/_realui/fmt-trigger", trigger_fmt, methods=["POST"]))
        routes.append(Route("/_realui/shutdown", trigger_shutdown, methods=["POST"]))

    app = Starlette(
        debug=dev_mode,
        lifespan=lifespan,
        routes=routes,
    )

    def reload_ui_threadsafe() -> bool:
        """
        Déclenche un rechargement `.realui` thread-safe depuis un thread annexe
        (notamment lors de l'appui sur la touche `r` dans le terminal).
        Retourne True si la compilation a réussi, False sinon.
        """
        loop = getattr(app.state, "loop", None)
        if loop is None or loop.is_closed() or not loop.is_running():
            return False
        future = asyncio.run_coroutine_threadsafe(
            _perform_hmr_reload("rechargé manuellement (r)"),
            loop,
        )
        try:
            had_error = future.result(timeout=5.0)
            return not had_error
        except Exception as exc:
            log_error(f"Échec du rechargement manuel : {exc}")
            return False

    app.state.loop = None
    app.state.reload_ui_threadsafe = reload_ui_threadsafe
    return app
