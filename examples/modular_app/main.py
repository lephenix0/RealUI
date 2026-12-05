from __future__ import annotations

import sys
from pathlib import Path

# Ajoute le dossier de l'exemple au `sys.path` pour importer le package local `actions`
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from actions.tasks import router as tasks_router
from realui import ui
from realui.session import Session

# Charge le dossier modulaire `ui/` et enregistre les actions du routeur `tasks`
ui.load(BASE_DIR / "ui")
ui.include(tasks_router)


@ui.on_connect
async def init_session(session: Session) -> None:
    """Initialise l'état privé de chaque nouvel onglet connecté."""
    session.state.setdefault("tasks", [])
    session.state.setdefault("total_label", "0 tâche")


@ui.action
async def toggle_theme(session: Session) -> None:
    """Bascule le thème de l'utilisateur entre clair et sombre."""
    current = session.state.get("theme_mode", "light")
    next_mode = "dark" if current != "dark" else "light"
    await session.set_theme(next_mode)


if __name__ == "__main__":
    ui.run()
