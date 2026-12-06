from __future__ import annotations

import os
import sys
import threading
import time
import urllib.request
import webbrowser
from collections.abc import Callable

from realui.logger import log_info, log_shortcuts_help, log_shortcuts_hint, log_warn


def clear_terminal() -> None:
    """Efface proprement l'écran du terminal sous Windows, macOS et Linux."""
    if sys.platform == "win32":
        os.system("cls")
    else:
        print("\033[2J\033[H", end="", flush=True)


def trigger_http_hmr(base_url: str) -> None:
    """Demande au serveur local de forcer une recompilation instantanée du .realui."""
    req = urllib.request.Request(f"{base_url}/_realui/hmr-trigger", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=2):
            pass
    except Exception:
        log_warn("Impossible de joindre le serveur pour le Hot Reload (redémarrage en cours ?).")


def trigger_http_fmt(base_url: str) -> None:
    """Demande au serveur local de formater immédiatement le fichier .realui actif."""
    req = urllib.request.Request(f"{base_url}/_realui/fmt-trigger", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=2):
            pass
    except Exception:
        log_warn("Impossible de joindre le serveur pour formater le fichier.")

def trigger_http_shutdown(base_url: str) -> None:
    """Prévient le serveur local d'envoyer un signal d'arrêt aux onglets connectés."""
    req = urllib.request.Request(f"{base_url}/_realui/shutdown", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=0.5):
            pass
    except Exception:
        pass

class TerminalShortcuts:
    """
    Écoute les raccourcis clavier interactifs (r, R, f, o, c, h, q) dans un thread dédié,
    sans bloquer le serveur ni la surveillance des fichiers.
    """

    def __init__(
            self,
            url: str,
            *,
            on_reload_ui: Callable[[], None] | None = None,
            on_format_ui: Callable[[], None] | None = None,
            on_restart_server: Callable[[], None] | None = None,
            on_quit: Callable[[], None],
            on_open_browser: Callable[[], None] | None = None,
        ) -> None:
            self.url = url
            self._on_reload_ui = on_reload_ui
            self._on_format_ui = on_format_ui
            self._on_restart_server = on_restart_server
            self._on_quit = on_quit
            self._on_open_browser = on_open_browser
            self._stop_event = threading.Event()
            self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Démarre l'écoute clavier uniquement si le terminal est interactif."""
        if not sys.stdin or not sys.stdin.isatty():
            return
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Arrête proprement l'écoute clavier."""
        self._stop_event.set()

    def _capabilities(self) -> tuple[bool, bool, bool]:
        """Retourne les capacités actives `(can_reload, can_restart, can_format)`."""
        return (
            self._on_reload_ui is not None,
            self._on_restart_server is not None,
            self._on_format_ui is not None,
        )

    def _handle_key(self, key: str) -> None:
        """Exécute l'action associée à la touche pressée."""
        if key == "r":
            if self._on_reload_ui is not None:
                self._on_reload_ui()
        elif key in ("f", "F"):
            if self._on_format_ui is not None:
                self._on_format_ui()
        elif key == "R":
            if self._on_restart_server is not None:
                self._on_restart_server()
            elif self._on_reload_ui is not None:
                log_info("Mode .realui seul : rechargement de l'interface...")
                self._on_reload_ui()
        elif key == "o":
            log_info(f"Ouverture du navigateur sur {self.url}")
            if self._on_open_browser is not None:
                self._on_open_browser()
            else:
                webbrowser.open(self.url)
        elif key == "c":
            clear_terminal()
            can_reload, can_restart, can_format = self._capabilities()
            log_shortcuts_hint(
                can_reload=can_reload,
                can_restart=can_restart,
                can_format=can_format,
            )
        elif key == "h":
            can_reload, can_restart, can_format = self._capabilities()
            log_shortcuts_help(
                can_reload=can_reload,
                can_restart=can_restart,
                can_format=can_format,
            )
        elif key in ("q", "\x03"):  # 'q' ou Ctrl+C
            log_info("Arrêt de Real UI...")
            self._stop_event.set()
            self._on_quit()

    def _run_loop(self) -> None:
        """Boucle de lecture non bloquante adaptée à Windows et Unix/macOS."""
        if sys.platform == "win32":
            import msvcrt

            while not self._stop_event.is_set():
                if msvcrt.kbhit():
                    ch = msvcrt.getwch()
                    # Ignore le deuxième octet des touches spéciales (flèches, F1-F12)
                    if ch in ("\x00", "\xe0"):
                        if msvcrt.kbhit():
                            msvcrt.getwch()
                        continue
                    self._handle_key(ch)
                else:
                    time.sleep(0.05)
            return

        # Lecture en mode cbreak sous Linux / macOS avec restauration garantie du terminal
        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            while not self._stop_event.is_set():
                ready, _, _ = select.select([sys.stdin], [], [], 0.05)
                if ready:
                    ch = sys.stdin.read(1)
                    if ch:
                        self._handle_key(ch)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)