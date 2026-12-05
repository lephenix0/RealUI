from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from watchfiles import awatch, watch

from realui.browser import DevBrowser
from realui.compiler import compile_screen_fragment
from realui.design import resolve_theme_meta
from realui.logger import log_error, log_hmr, log_info, log_server
from realui.parser import RealUISyntaxError
from realui.project import load_project
from realui.session import SessionManager
from realui.shortcuts import (
    TerminalShortcuts,
    trigger_http_fmt,
    trigger_http_hmr,
    trigger_http_shutdown,
)

# Dossiers ignorés pendant la surveillance des fichiers Python
IGNORED_DIRS = {".venv", "venv", "__pycache__", ".git", "dist", "build", ".mypy_cache"}


def _is_relevant_py_file(path_str: str) -> bool:
    """Vérifie qu'un fichier modifié est un fichier Python métier (hors .venv/.git)."""
    path = Path(path_str)
    if path.suffix != ".py":
        return False
    return not any(part in IGNORED_DIRS for part in path.parts)


def _is_port_open(host: str, port: int) -> bool:
    """Retourne True si un serveur écoute actuellement sur host:port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex((host, port)) == 0


def _wait_for_port_state(
    host: str, port: int, *, open_expected: bool, timeout: float = 5.0
) -> bool:
    """Attend que le port passe à l'état souhaité (ouvert au démarrage, libre après arrêt)."""
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if _is_port_open(host, port) == open_expected:
            return True
        time.sleep(0.08)
    return False


def _kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    """Termine proprement le processus worker et tous ses sous-processus."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        process.terminate()
    try:
        process.wait(timeout=3)
    except subprocess.TimeoutExpired:
        process.kill()


async def push_ui_update(
    ui_file: Path,
    sessions: SessionManager,
    *,
    shared_state: dict[str, object] | None = None,
    theme_overrides: dict[str, Any] | None = None,
    reason: str = "mis à jour",
    last_had_error: bool = False,
) -> bool:
    """
    Recompile le fichier `.realui` unique ou le dossier modulaire `ui/` et diffuse à chaque
    utilisateur le rendu de son écran actif avec ses données dynamiques (`ui.state` + `session.state`).
    Une erreur isolée dans un écran ou composant ne bloque jamais la mise à jour des autres écrans.
    """
    target = ui_file.resolve()
    start = time.perf_counter()
    base_state = shared_state or {}
    try:
        doc = load_project(target)
        if theme_overrides:
            doc.theme = {**doc.theme, **theme_overrides}

        # Erreur globale bloquante (ex: `theme.realui` invalide) -> affiche l'overlay en dev
        if doc.global_errors:
            err = doc.global_errors[0]
            log_error(f"{err.filename}:{err.line}:{err.col} — {err.message}")
            await sessions.broadcast_json(
                {
                    "type": "hmr_error",
                    "title": "REAL UI SYNTAX ERROR",
                    "location": f"{err.filename} — ligne {err.line}, colonne {err.col}",
                    "message": err.message,
                }
            )
            return True

        # Signale dans le terminal les erreurs isolées éventuelles sans bloquer les autres écrans
        for screen_err in doc.screen_errors.values():
            log_error(
                f"[écran isolé] {screen_err.filename}:{screen_err.line}:{screen_err.col} — {screen_err.message}"
            )
        for comp_err in doc.component_errors.values():
            log_error(
                f"[composant isolé] {comp_err.filename}:{comp_err.line}:{comp_err.col} — {comp_err.message}"
            )

        all_screens = set(doc.screens.keys()) | set(doc.screen_errors.keys())
        theme_meta = resolve_theme_meta(doc.theme)
        elapsed_ms = max(1, int((time.perf_counter() - start) * 1000))

        notified = 0
        for session in sessions.all_sessions():
            screen_name = (
                session.current_screen
                if session.current_screen in all_screens
                else doc.default_screen
            )
            session.current_screen = screen_name
            ctx = {**base_state, **session.state}
            html_fragment, css_text = compile_screen_fragment(
                doc, screen_name=screen_name, context=ctx
            )
            try:
                await session.send_json(
                    {
                        "type": "hmr_update",
                        "html": html_fragment,
                        "css": css_text,
                        "theme": theme_meta,
                    }
                )
                notified += 1
            except Exception:
                sessions.detach(session)

        client_info = (
            f"{notified} client(s) notifié(s)"
            if notified > 0
            else "aucun navigateur connecté"
        )
        if last_had_error:
            log_hmr(f"{target.name} corrigé et rechargé ({client_info}, {elapsed_ms} ms)")
        else:
            log_hmr(f"{target.name} {reason} ({client_info}, {elapsed_ms} ms)")
        return False

    except RealUISyntaxError as err:
        log_error(f"{target.name}:{err.line}:{err.col} — {err.message}")
        await sessions.broadcast_json(
            {
                "type": "hmr_error",
                "title": "REAL UI SYNTAX ERROR",
                "location": f"{err.filename} — ligne {err.line}, colonne {err.col}",
                "message": err.message,
            }
        )
        return True
    except Exception as err:
        log_error(f"Erreur de compilation : {err}")
        await sessions.broadcast_json(
            {
                "type": "hmr_error",
                "title": "REAL UI COMPILE ERROR",
                "location": str(target),
                "message": str(err),
            }
        )
        return True


async def watch_ui_file(
    ui_file: Path,
    sessions: SessionManager,
    shared_state: dict[str, object] | None = None,
    theme_overrides: dict[str, Any] | None = None,
) -> None:
    """
    Surveille en arrière-plan un fichier `.realui` unique ou l'arborescence complète
    d'un dossier modulaire `ui/` et pousse chaque sauvegarde `.realui` en direct.
    """
    target = ui_file.resolve()
    is_dir = target.is_dir()
    watch_root = target if is_dir else target.parent
    last_had_error = False

    async for changes in awatch(watch_root):
        changed_paths = {Path(path).resolve() for _, path in changes}
        if is_dir:
            # En mode dossier, on ne réagit qu'aux modifications de fichiers `.realui`
            if not any(p.suffix == ".realui" for p in changed_paths):
                continue
        else:
            if target not in changed_paths:
                continue

        last_had_error = await push_ui_update(
            target,
            sessions,
            shared_state=shared_state,
            theme_overrides=theme_overrides,
            reason="mis à jour",
            last_had_error=last_had_error,
        )


def run_with_python_reloader(
    command: list[str],
    watch_dir: Path,
    url: str = "http://127.0.0.1:8000",
) -> None:
    """
    Superviseur principal : gère le worker Python, la fenêtre navigateur dédiée
    (fermée instantanément sur 'q') et les 7 raccourcis clavier interactifs.
    """
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8000

    # Vérifie que le port est libre avant de démarrer pour éviter WinError 10048
    if _is_port_open(host, port):
        log_error(
            f"Le port {port} est déjà occupé. Fermez l'autre instance ou utilisez --port {port + 1}."
        )
        return

    open_on_start = os.environ.get("REALUI_NO_BROWSER") != "1"

    # Le superviseur pilote le navigateur : le worker n'en ouvre jamais un second
    worker_env = os.environ.copy()
    worker_env["REALUI_WORKER"] = "1"
    worker_env["REALUI_NO_BROWSER"] = "1"

    lock = threading.Lock()
    stop_event = threading.Event()
    process: subprocess.Popen[bytes] | None = None
    browser = DevBrowser()

    def _stop_worker() -> None:
        nonlocal process
        if process is not None:
            _kill_process_tree(process)
            process = None
            # Attend la libération effective du socket sous Windows
            _wait_for_port_state(host, port, open_expected=False, timeout=3.0)

    def _spawn() -> None:
        nonlocal process
        process = subprocess.Popen(command, env=worker_env)

    def _restart_worker(reason: str) -> None:
        with lock:
            if stop_event.is_set():
                return
            log_server(reason)
            _stop_worker()
            _spawn()

    def _quit_all() -> None:
        stop_event.set()
        trigger_http_shutdown(url)
        browser.close()  # Ferme instantanément la fenêtre du navigateur
        with lock:
            _stop_worker()

    shortcuts = TerminalShortcuts(
        url=url,
        on_reload_ui=lambda: trigger_http_hmr(url),
        on_format_ui=lambda: trigger_http_fmt(url),
        on_restart_server=lambda: _restart_worker("Redémarrage manuel demandé (R)..."),
        on_open_browser=lambda: browser.open(url),
        on_quit=_quit_all,
    )

    try:
        with lock:
            _spawn()

        # Ouvre la fenêtre dédiée dès que le serveur écoute réellement
        if open_on_start:

            def _open_when_ready() -> None:
                if _wait_for_port_state(host, port, open_expected=True, timeout=6.0):
                    if not stop_event.is_set():
                        browser.open(url)

            threading.Thread(target=_open_when_ready, daemon=True).start()

        shortcuts.start()

        for changes in watch(watch_dir, stop_event=stop_event):
            if stop_event.is_set():
                break
            py_changes = [Path(p).name for _, p in changes if _is_relevant_py_file(p)]
            if not py_changes:
                continue
            changed_label = ", ".join(sorted(set(py_changes)))
            _restart_worker(f"{changed_label} modifié — redémarrage en cours...")
    except KeyboardInterrupt:
        stop_event.set()
        log_info("Serveur arrêté.")
    finally:
        shortcuts.stop()
        browser.close()
        with lock:
            _stop_worker()
