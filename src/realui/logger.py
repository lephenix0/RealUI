from __future__ import annotations

import os
import sys
from datetime import datetime

# Active les séquences de couleurs ANSI dans PowerShell / cmd.exe sous Windows
if sys.platform == "win32":
    os.system("")

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
BLUE = "\033[34m"


def _timestamp() -> str:
    """Retourne l'heure courante formatée [HH:MM:SS] en gris discret."""
    now = datetime.now().strftime("%H:%M:%S")
    return f"{DIM}[{now}]{RESET}"


def log_shortcuts_hint() -> None:
    """Affiche la barre discrète des raccourcis clavier disponibles."""
    print(
        f"  {DIM}Raccourcis :{RESET} "
        f"{BOLD}r{RESET} reload  •  "
        f"{BOLD}R{RESET} restart  •  "
        f"{BOLD}f{RESET} formater  •  "
        f"{BOLD}o{RESET} ouvrir  •  "
        f"{BOLD}c{RESET} effacer  •  "
        f"{BOLD}h{RESET} aide  •  "
        f"{BOLD}q{RESET} quitter\n",
        flush=True,
    )


def log_shortcuts_help() -> None:
    """Affiche le détail complet des 6 raccourcis interactifs."""
    print(f"\n  {BOLD}{CYAN}Raccourcis Real UI{RESET}")
    print(f"  {BOLD}r{RESET}  → Hot Reload instantané du fichier .realui")
    print(f"  {BOLD}R{RESET}  → Hot Restart complet du serveur Python")
    print(f"  {BOLD}f{RESET}  → Formater le code")
    print(f"  {BOLD}o{RESET}  → Ouvrir l'application dans le navigateur")
    print(f"  {BOLD}c{RESET}  → Effacer le terminal")
    print(f"  {BOLD}h{RESET}  → Afficher cette aide")
    print(f"  {BOLD}q{RESET}  → Quitter proprement\n", flush=True)


def log_banner(version: str, url: str, target: str, dev_mode: bool, elapsed_ms: int) -> None:
    """Affiche la bannière de démarrage style Vite/Svelte dans le terminal."""
    mode_label = f"{GREEN}dev (Hot Reload actif){RESET}" if dev_mode else f"{BLUE}production{RESET}"
    print(f"\n  {BOLD}{CYAN}REAL UI v{version}{RESET}  {DIM}prêt en {elapsed_ms} ms{RESET}\n")
    print(f"  {GREEN}➜{RESET}  {BOLD}Local :{RESET}   {CYAN}{url}{RESET}")
    print(f"  {GREEN}➜{RESET}  {BOLD}Fichier :{RESET} {target}")
    print(f"  {GREEN}➜{RESET}  {BOLD}Mode :{RESET}    {mode_label}\n", flush=True)
    if dev_mode:
        log_shortcuts_hint()


def log_info(message: str) -> None:
    """Journalise une information utilisateur (raccourcis, formatage)."""
    print(f"{_timestamp()} {BLUE}[info]{RESET} {message}", flush=True)


def log_hmr(message: str) -> None:
    """Journalise une mise à jour instantanée du fichier .realui."""
    print(f"{_timestamp()} {GREEN}[hmr]{RESET} {message}", flush=True)


def log_server(message: str) -> None:
    """Journalise un événement du serveur (redémarrage Python)."""
    print(f"{_timestamp()} {CYAN}[serveur]{RESET} {message}", flush=True)


def log_warn(message: str) -> None:
    """Journalise un avertissement."""
    print(f"{_timestamp()} {YELLOW}[attention]{RESET} {message}", flush=True)


def log_error(message: str) -> None:
    """Journalise une erreur de syntaxe .realui ou une exception Python."""
    print(f"{_timestamp()} {RED}[erreur]{RESET} {message}", file=sys.stderr, flush=True)