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


def format_shortcuts_hint(
    *,
    can_reload: bool = True,
    can_restart: bool = False,
    can_format: bool = False,
) -> str:
    """Formate la ligne discrète des raccourcis réellement actifs pour le mode courant."""
    items: list[str] = []
    if can_reload:
        items.append(f"{BOLD}r{RESET} reload")
    if can_restart:
        items.append(f"{BOLD}R{RESET} restart")
    if can_format:
        items.append(f"{BOLD}f{RESET} formater")
    items.extend(
        [
            f"{BOLD}o{RESET} ouvrir",
            f"{BOLD}c{RESET} effacer",
            f"{BOLD}h{RESET} aide",
            f"{BOLD}q{RESET} quitter",
        ]
    )
    return f"  {DIM}Raccourcis :{RESET} " + "  •  ".join(items)


def format_shortcuts_help(
    *,
    can_reload: bool = True,
    can_restart: bool = False,
    can_format: bool = False,
) -> str:
    """Formate le détail aligné des raccourcis clavier réellement actifs."""
    lines = [f"\n  {BOLD}{CYAN}Raccourcis Real UI{RESET}"]
    if can_reload:
        lines.append(f"  {BOLD}r{RESET}  → Recharger l'interface (.realui)")
    if can_restart:
        lines.append(f"  {BOLD}R{RESET}  → Redémarrer le serveur Python")
    if can_format:
        lines.append(f"  {BOLD}f{RESET}  → Formater le code (.realui)")
    lines.extend(
        [
            f"  {BOLD}o{RESET}  → Ouvrir l'application dans le navigateur",
            f"  {BOLD}c{RESET}  → Effacer le terminal",
            f"  {BOLD}h{RESET}  → Afficher cette aide",
            f"  {BOLD}q{RESET}  → Quitter proprement\n",
        ]
    )
    return "\n".join(lines)


def log_shortcuts_hint(
    *,
    can_reload: bool = True,
    can_restart: bool = False,
    can_format: bool = False,
) -> None:
    """Affiche la barre discrète des raccourcis clavier disponibles."""
    print(
        format_shortcuts_hint(
            can_reload=can_reload,
            can_restart=can_restart,
            can_format=can_format,
        )
        + "\n",
        flush=True,
    )


def log_shortcuts_help(
    *,
    can_reload: bool = True,
    can_restart: bool = False,
    can_format: bool = False,
) -> None:
    """Affiche le détail complet des raccourcis interactifs actifs."""
    print(
        format_shortcuts_help(
            can_reload=can_reload,
            can_restart=can_restart,
            can_format=can_format,
        ),
        flush=True,
    )


def log_banner(
    version: str,
    url: str,
    target: str,
    dev_mode: bool,
    elapsed_ms: int,
    *,
    show_shortcuts: bool = True,
    can_reload: bool = True,
    can_restart: bool = False,
    can_format: bool | None = None,
) -> None:
    """Affiche la bannière de démarrage et les raccourcis clavier actifs dans le terminal."""
    mode_label = f"{GREEN}dev (Hot Reload actif){RESET}" if dev_mode else f"{CYAN}interactif{RESET}"
    print(f"\n  {BOLD}{CYAN}REAL UI v{version}{RESET}  {DIM}prêt en {elapsed_ms} ms{RESET}\n")
    print(f"  {GREEN}➜{RESET}  {BOLD}Local :{RESET}   {CYAN}{url}{RESET}")
    print(f"  {GREEN}➜{RESET}  {BOLD}Fichier :{RESET} {target}")
    print(f"  {GREEN}➜{RESET}  {BOLD}Mode :{RESET}    {mode_label}\n", flush=True)
    if show_shortcuts:
        resolved_format = dev_mode if can_format is None else can_format
        log_shortcuts_hint(
            can_reload=can_reload,
            can_restart=can_restart,
            can_format=resolved_format,
        )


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