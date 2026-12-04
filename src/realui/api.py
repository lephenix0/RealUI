from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

import uvicorn
from starlette.applications import Starlette

from realui.logger import log_banner
from realui.reloader import run_with_python_reloader
from realui.server import ActionHandler, create_asgi_app
from realui.session import SessionManager
from realui.shortcuts import TerminalShortcuts, trigger_http_fmt, trigger_http_hmr

class RealUI:
    """Façade principale du framework Real UI (chargement, actions, broadcast, lancement)."""

    def __init__(self) -> None:
        self._ui_file: Path | None = None
        self._title: str = "Real UI"
        self._actions: dict[str, ActionHandler] = {}
        self._sessions = SessionManager()

    def load(self, path: str | Path, title: str = "Real UI") -> None:
        """Charge le fichier d'interface .realui principal."""
        resolved = Path(path).resolve()
        if not resolved.exists():
            raise FileNotFoundError(f"Fichier .realui introuvable : {resolved}")
        self._ui_file = resolved
        self._title = title

    def action(
        self, func_or_name: ActionHandler | str | None = None
    ) -> Callable[..., Any]:
        """
        Décorateur d'enregistrement explicite d'une action serveur.
        Exemples :
            @ui.action
            async def handle_valider(session: Session): ...

            @ui.action("valider")
            async def ma_fonction(session: Session): ...
        """
        if callable(func_or_name):
            self._actions[func_or_name.__name__] = func_or_name
            return func_or_name

        custom_name = func_or_name

        def decorator(fn: ActionHandler) -> ActionHandler:
            name = custom_name or fn.__name__
            self._actions[name] = fn
            return fn

        return decorator

    async def broadcast(
        self,
        target_id: str,
        *,
        text: str | None = None,
        value: str | None = None,
    ) -> None:
        """Met à jour un composant simultanément chez TOUS les utilisateurs connectés."""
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

    @property
    def connected_users(self) -> int:
        """Retourne le nombre de sessions actuellement connectées."""
        return self._sessions.count

    @property
    def asgi_app(self) -> Starlette:
        """Expose l'application ASGI pour l'intégrer dans FastAPI, Starlette ou Django."""
        if self._ui_file is None:
            raise RuntimeError("Appelez ui.load('app.realui') avant d'utiliser asgi_app.")
        return create_asgi_app(
            self._ui_file,
            actions=self._actions,
            sessions=self._sessions,
            title=self._title,
            dev_mode=False,
        )

    def run(
            self,
            host: str | None = None,
            port: int | None = None,
            reload: bool = True,
            open_browser: bool = True,
        ) -> None:
            """
            Lance le serveur Real UI avec Hot Reload et raccourcis clavier interactifs.
            """
            if self._ui_file is None:
                raise RuntimeError("Appelez ui.load('app.realui') avant ui.run().")

            resolved_host = host or os.environ.get("REALUI_HOST", "127.0.0.1")
            resolved_port = port or int(os.environ.get("REALUI_PORT", "8000"))
            url = f"http://{resolved_host}:{resolved_port}"

            # Si on lance directement un script Python en mode dev, on démarre le superviseur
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
                title=self._title,
                dev_mode=reload,
            )
            elapsed_ms = max(1, int((time.perf_counter() - start_time) * 1000))

            log_banner(
                version="1.0.0",
                url=url,
                target=self._ui_file.name,
                dev_mode=reload,
                elapsed_ms=elapsed_ms,
            )

            should_open = open_browser and os.environ.get("REALUI_NO_BROWSER") != "1"
            if should_open:
                threading.Timer(0.6, lambda: webbrowser.open(url)).start()

            config = uvicorn.Config(
                app, host=resolved_host, port=resolved_port, log_level="error"
            )
            server = uvicorn.Server(config)

           # En lancement direct (.realui seul), on pilote aussi le navigateur via DevBrowser
            browser = None
            shortcuts = None
            if reload and not is_worker:
                from realui.browser import DevBrowser

                browser = DevBrowser()
                should_open = open_browser and os.environ.get("REALUI_NO_BROWSER") != "1"
                if should_open:
                    threading.Timer(0.6, lambda: browser.open(url)).start()

                if reload:
                    from realui.shortcuts import(
                        TerminalShortcuts,
                        trigger_http_fmt,
                        trigger_http_hmr,
                        trigger_http_shutdown
                    )
                    
                def _stop_server() -> None:
                    trigger_http_shutdown(url)
                    browser.close()
                    server.should_exit = True

                shortcuts = TerminalShortcuts(
                    url=url,
                    on_reload_ui=lambda: trigger_http_hmr(url),
                    on_format_ui=lambda: trigger_http_fmt(url),
                    on_restart_server=None,
                    on_quit=_stop_server,
                    open_browser=lambda: browser.open(url)
                )
                shortcuts.start()

            try:
                server.run()
            finally:
                if shortcuts is not None:
                    shortcuts.stop()
                    browser.close()


# Instance globale prête à l'emploi
ui = RealUI()