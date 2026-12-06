from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import fields
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette

from realui.logger import log_banner, log_info
from realui.reloader import run_with_python_reloader
from realui.router import Router
from realui.security import SecurityConfig, normalize_guards
from realui.server import ActionHandler, create_asgi_app
from realui.session import SessionManager


class _RealUIASGIApp:
    """
    Adaptateur hybride ASGI rétrocompatible :
      - utilisable directement comme application ASGI (`app.asgi_app`),
      - ou appelable comme fabrique (`app.mount("/admin", ui.asgi_app())` / `ui.asgi_app(dev_mode=True)`).
    """

    def __init__(self, factory: Callable[..., Starlette]) -> None:
        self._factory = factory
        self._default_app: Starlette | None = None

    def _get_default(self) -> Starlette:
        if self._default_app is None:
            self._default_app = self._factory(dev_mode=False)
        return self._default_app

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        # Appel ASGI standard `(scope, receive, send)`
        if (
            len(args) == 3
            and not kwargs
            and isinstance(args[0], dict)
            and "type" in args[0]
        ):
            return self._get_default()(*args)

        # Appel fabrique `ui.asgi_app()` ou `ui.asgi_app(dev_mode=True)`
        if len(args) == 1 and isinstance(args[0], bool) and "dev_mode" not in kwargs:
            return self._factory(dev_mode=args[0])
        return self._factory(dev_mode=bool(kwargs.get("dev_mode", False)))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get_default(), name)


class RealUI:
    """Façade principale du framework Real UI (état global, actions, broadcast, lancement)."""

    def __init__(self) -> None:
        self._ui_file: Path | None = None
        self._title: str = "Real UI"
        self._actions: dict[str, ActionHandler] = {}
        # Gardes d'autorisation globaux (@ui.guard) et par action (@ui.action(guard=...))
        self._global_guards: list[Callable[..., Any]] = []
        self._action_guards: dict[str, list[Callable[..., Any]]] = {}
        # Configuration du socle de sécurité serveur
        self.security: SecurityConfig = SecurityConfig()
        # Callbacks exécutés à l'ouverture de chaque nouvelle session WebSocket (@ui.on_connect)
        self._on_connect_handlers: list[ActionHandler] = []
        # Repli optionnel lorsqu'une action n'a pas de handler enregistré (utilisé par `realui preview`)
        self._fallback_action: Callable[..., Any] | None = None
        # Surcharges de thème en mémoire (ex: `--preset` sur `realui demo`) sans écrire sur disque
        self._theme_overrides: dict[str, Any] = {}
        self._sessions = SessionManager()
        # État partagé accessible dans tous les fichiers .realui (@for, @if, {var})
        self.state: dict[str, Any] = {}

    def configure_security(self, **kwargs: Any) -> SecurityConfig:
        """Met à jour la configuration de sécurité (`SecurityConfig`) de l'application."""
        valid_fields = {f.name for f in fields(SecurityConfig)}
        unknown = set(kwargs.keys()) - valid_fields
        if unknown:
            unknown_str = ", ".join(sorted(unknown))
            raise TypeError(f"Paramètre(s) SecurityConfig inconnu(s) : {unknown_str}")
        merged = {f.name: getattr(self.security, f.name) for f in fields(SecurityConfig)}
        merged.update(kwargs)
        self.security = SecurityConfig(**merged)
        return self.security

    def load(self, path: str | Path, title: str = "Real UI") -> None:
        """Charge le fichier `.realui` unique ou le dossier modulaire `ui/`."""
        resolved = Path(path).resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Chemin Real UI introuvable : {resolved}")
        self._ui_file = resolved
        self._title = title

    def include(self, router: Router) -> None:
        """Fusionne les actions et les gardes d'un `Router` modulaire dans l'application Real UI."""
        self._actions.update(router.actions)
        for action_name in router.actions:
            combined_guards = [
                *router.router_guards,
                *router.guards.get(action_name, []),
            ]
            if combined_guards:
                self._action_guards.setdefault(action_name, []).extend(combined_guards)

    def guard(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Décorateur enregistrant un garde d'autorisation global sur toutes les actions."""
        self._global_guards.append(fn)
        return fn

    def on_connect(self, fn: ActionHandler) -> ActionHandler:
        """Décorateur enregistrant un callback exécuté à la connexion de chaque session."""
        self._on_connect_handlers.append(fn)
        return fn

    def set_fallback_action(self, fn: Callable[..., Any]) -> None:
        """Définit un gestionnaire de repli appelé pour toute action non enregistrée."""
        self._fallback_action = fn

    def set_theme_overrides(self, **kwargs: Any) -> None:
        """Applique des surcharges de thème en mémoire sans modifier les fichiers sources."""
        self._theme_overrides.update(kwargs)

    def action(
        self,
        func_or_name: ActionHandler | str | None = None,
        *,
        name: str | None = None,
        guard: Callable[..., Any] | Iterable[Callable[..., Any]] | None = None,
    ) -> Callable[..., Any]:
        """Décorateur d'enregistrement explicite d'une action serveur (@ui.action)."""
        action_guards = normalize_guards(guard)

        if callable(func_or_name):
            action_name = name or func_or_name.__name__
            self._actions[action_name] = func_or_name
            if action_guards:
                self._action_guards.setdefault(action_name, []).extend(action_guards)
            return func_or_name

        custom_name = name if name is not None else func_or_name

        def decorator(fn: ActionHandler) -> ActionHandler:
            action_name = custom_name or fn.__name__
            self._actions[action_name] = fn
            if action_guards:
                self._action_guards.setdefault(action_name, []).extend(action_guards)
            return fn

        return decorator

    async def broadcast(
        self,
        target_id: str,
        *,
        text: str | None = None,
        value: str | None = None,
    ) -> None:
        """Met à jour un composant ciblé simultanément chez TOUS les utilisateurs connectés."""
        if text is not None:
            await self._sessions.broadcast_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_text",
                    "value": str(text),
                }
            )
        if value is not None:
            await self._sessions.broadcast_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_value",
                    "value": str(value),
                }
            )

    async def broadcast_render(self) -> None:
        """Re-rend l'écran actif de TOUS les utilisateurs connectés (listes temps réel)."""
        for session in self._sessions.all_sessions():
            try:
                await session.render()
            except Exception:
                self._sessions.detach(session)

    @property
    def connected_users(self) -> int:
        """Retourne le nombre de sessions actuellement connectées."""
        return self._sessions.count

    def _build_asgi_app(self, *, dev_mode: bool = False) -> Starlette:
        """Construit une application ASGI Starlette prête à être montée sous n'importe quel préfixe."""
        if self._ui_file is None:
            raise RuntimeError("Appelez ui.load('app.realui') avant d'utiliser asgi_app.")
        return create_asgi_app(
            self._ui_file,
            actions=self._actions,
            sessions=self._sessions,
            shared_state=self.state,
            on_connect_handlers=self._on_connect_handlers,
            title=self._title,
            dev_mode=dev_mode,
            security_config=self.security,
            global_guards=self._global_guards,
            action_guards=self._action_guards,
            fallback_action=self._fallback_action,
            theme_overrides=self._theme_overrides,
        )

    @property
    def asgi_app(self) -> Any:
        """
        Expose l'application ASGI pour l'intégrer dans n'importe quel serveur ou routeur ASGI.
        Supporte à la fois `app.mount("/admin", ui.asgi_app())` (avec `dev_mode=False` par défaut)
        et l'accès direct `ui.asgi_app`.
        """
        if self._ui_file is None:
            raise RuntimeError("Appelez ui.load('app.realui') avant d'utiliser asgi_app.")
        return _RealUIASGIApp(self._build_asgi_app)

    def run(
        self,
        host: str | None = None,
        port: int | None = None,
        reload: bool = True,
        open_browser: bool = True,
    ) -> None:
        """Lance le serveur Real UI avec Hot Reload et raccourcis clavier interactifs."""
        if self._ui_file is None:
            raise RuntimeError("Appelez ui.load('app.realui') avant ui.run().")

        resolved_host = host or os.environ.get("REALUI_HOST", "127.0.0.1")
        resolved_port = port or int(os.environ.get("REALUI_PORT", "8000"))
        url = f"http://{resolved_host}:{resolved_port}"

        is_worker = os.environ.get("REALUI_WORKER") == "1"
        launched_script = (
            Path(sys.argv[0]).resolve()
            if sys.argv and sys.argv[0].endswith(".py")
            else None
        )

        if reload and not is_worker and launched_script and launched_script.exists():
            run_with_python_reloader(
                command=[sys.executable, *sys.argv],
                watch_dir=launched_script.parent,
                url=url,
            )
            return

        start_time = time.perf_counter()
        app = create_asgi_app(
            self._ui_file,
            actions=self._actions,
            sessions=self._sessions,
            shared_state=self.state,
            on_connect_handlers=self._on_connect_handlers,
            title=self._title,
            dev_mode=reload,
            security_config=self.security,
            global_guards=self._global_guards,
            action_guards=self._action_guards,
            fallback_action=self._fallback_action,
            theme_overrides=self._theme_overrides,
        )
        elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))

        reload_callback = getattr(app.state, "reload_ui_threadsafe", None)
        if reload_callback is None and reload:
            from realui.shortcuts import trigger_http_hmr

            reload_callback = lambda: trigger_http_hmr(url)  # noqa: E731

        can_reload = reload_callback is not None
        can_restart = is_worker
        can_format = reload

        log_banner(
            version="1.0.0",
            url=url,
            target=self._ui_file.name,
            dev_mode=reload,
            elapsed_ms=elapsed_ms,
            show_shortcuts=True,
            can_reload=can_reload,
            can_restart=can_restart,
            can_format=can_format,
        )

        config = uvicorn.Config(
            app, host=resolved_host, port=resolved_port, log_level="error"
        )
        server = uvicorn.Server(config)

        browser = None
        shortcuts = None
        if not is_worker:
            from realui.browser import DevBrowser
            from realui.shortcuts import (
                TerminalShortcuts,
                trigger_http_fmt,
                trigger_http_shutdown,
            )

            browser = DevBrowser()
            should_open = open_browser and os.environ.get("REALUI_NO_BROWSER") != "1"
            if should_open:
                threading.Timer(0.6, lambda: browser.open(url)).start()

            def _stop_server() -> None:
                if reload:
                    trigger_http_shutdown(url)
                browser.close()
                server.should_exit = True

            shortcuts = TerminalShortcuts(
                url=url,
                on_reload_ui=reload_callback,
                on_format_ui=(lambda: trigger_http_fmt(url)) if can_format else None,
                on_restart_server=None,
                on_open_browser=lambda: browser.open(url),
                on_quit=_stop_server,
            )
            shortcuts.start()

        try:
            server.run()
        except (KeyboardInterrupt, asyncio.CancelledError):
            log_info("Serveur arrêté.")
        finally:
            if shortcuts is not None:
                shortcuts.stop()
            if browser is not None:
                browser.close()


ui = RealUI()