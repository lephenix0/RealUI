from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

from realui.logger import log_warn


def _find_chromium_executable() -> str | None:
    """Recherche Chrome, Edge ou Brave sur Windows, macOS ou Linux."""
    candidates: list[str] = []

    if sys.platform == "win32":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        local_app_data = os.environ.get("LOCALAPPDATA", "")

        candidates = [
            str(Path(program_files) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(program_files_x86) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(local_app_data) / "Google" / "Chrome" / "Application" / "chrome.exe"),
            str(Path(program_files_x86) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(program_files) / "Microsoft" / "Edge" / "Application" / "msedge.exe"),
            str(Path(program_files) / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe"),
        ]
    elif sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ]
    else:
        for cmd in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
            found = shutil.which(cmd)
            if found:
                candidates.append(found)

    for path in candidates:
        if path and Path(path).exists():
            return path
    return None


class DevBrowser:
    """
    Lance une instance isolée du navigateur (façon Flutter) afin de pouvoir
    la fermer instantanément et proprement lorsque l'utilisateur appuie sur 'q'.
    """

    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None
        self._profile_dir: Path | None = None

    def open(self, url: str) -> None:
        """Ouvre l'URL dans une fenêtre dédiée contrôlée par Real UI."""
        # Si une fenêtre pilotée tourne déjà, on évite d'en dupliquer une seconde
        if self._process is not None and self._process.poll() is None:
            return

        exe = _find_chromium_executable()
        if exe is None:
            log_warn("Chrome/Edge introuvable : ouverture dans le navigateur par défaut.")
            webbrowser.open(url)
            return

        # Profil temporaire isolé : indispensable pour obtenir un vrai PID indépendant
        self._profile_dir = Path(tempfile.mkdtemp(prefix="realui_browser_"))
        args = [
            exe,
            f"--user-data-dir={self._profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-default-apps",
            url,
        ]

        # Désactive les logs bruyants de Chromium dans le terminal
        self._process = subprocess.Popen(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def close(self) -> None:
        """Ferme instantanément la fenêtre du navigateur et nettoie son profil temporaire."""
        if self._process is not None and self._process.poll() is None:
            if sys.platform == "win32":
                # /T ferme le processus navigateur ainsi que tous ses processus enfants
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(self._process.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                self._process.terminate()
                try:
                    self._process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self._process.kill()
        self._process = None

        # Supprime le profil temporaire après fermeture
        if self._profile_dir is not None:
            shutil.rmtree(self._profile_dir, ignore_errors=True)
            self._profile_dir = None