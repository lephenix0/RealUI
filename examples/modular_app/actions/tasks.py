from __future__ import annotations

from realui import Router
from realui.session import Session

# Routeur dédié aux actions sur les tâches (préfixées automatiquement en `tasks.*`)
router = Router(prefix="tasks")


@router.action
async def create(session: Session) -> None:
    """Lit le champ `task_title`, ajoute la tâche à la session et revient sur `home`."""
    title = str(await session.get_value("task_title")).strip()
    if not title:
        await session.notify("Veuillez saisir un titre.", tone="error")
        return

    tasks: list[dict[str, str]] = session.state.setdefault("tasks", [])
    tasks.append({"id": str(len(tasks) + 1), "title": title})
    session.state["total_label"] = f"{len(tasks)} tâche(s)"
    await session.navigate("home")
    await session.notify("Tâche ajoutée.", tone="success")


@router.action
async def delete(session: Session, arg: str = "") -> None:
    """Supprime la tâche identifiée par `arg` et rafraîchit l'écran courant."""
    tasks: list[dict[str, str]] = session.state.get("tasks", [])
    session.state["tasks"] = [t for t in tasks if t["id"] != arg]
    session.state["total_label"] = f"{len(session.state['tasks'])} tâche(s)"
    await session.render()
