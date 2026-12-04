import uuid
from pathlib import Path

from realui import Session, ui

ui.load(Path(__file__).parent / "app.realui", title="Real UI — Tâches CRUD")

# Liste de tâches initiale stockée dans l'état global partagé
TASKS: list[dict[str, str | bool]] = [
    {
        "id": "t1",
        "title": "Valider le moteur @for et @if",
        "description": "Tester l'ajout, la suppression et l'état vide sans écrire de HTML.",
        "priority": "high",
        "done": False,
    },
    {
        "id": "t2",
        "title": "Tester la synchro multi-onglets",
        "description": "Ouvrir deux onglets côte à côte et cocher une tâche.",
        "priority": "normal",
        "done": True,
    },
]


def sync_state() -> None:
    """Met en forme les données dérivées pour l'affichage dans app.realui."""
    formatted = []
    for t in TASKS:
        done = bool(t["done"])
        priority = str(t["priority"])
        if done:
            status_label, level = "Terminée", "success"
        elif priority == "high":
            status_label, level = "Urgente", "danger"
        else:
            status_label, level = "En cours", "primary"

        formatted.append(
            {
                "id": str(t["id"]),
                "title": str(t["title"]),
                "description": str(t["description"]) or "Aucune description.",
                "status_label": status_label,
                "level": level,
                "toggle_label": "Rouvrir" if done else "Terminer",
            }
        )

    count = len(formatted)
    ui.state["tasks"] = formatted
    ui.state["total_label"] = f"{count} tâche" if count <= 1 else f"{count} tâches"


# Initialise l'état avant le démarrage du serveur
sync_state()


@ui.action
async def add_task(session: Session) -> None:
    """Crée une tâche depuis le formulaire et met à jour tous les utilisateurs."""
    data = await session.get_values("task_title", "task_priority", "task_desc")
    title = str(data["task_title"]).strip()
    if not title:
        await session.notify("Le titre de la tâche est obligatoire.", tone="error")
        return

    TASKS.insert(
        0,
        {
            "id": uuid.uuid4().hex[:6],
            "title": title,
            "description": str(data["task_desc"]).strip(),
            "priority": str(data["task_priority"]),
            "done": False,
        },
    )
    sync_state()
    await session.notify("Tâche ajoutée !", tone="success")
    await session.navigate("home")
    await ui.broadcast_render()


@ui.action
async def toggle_task(session: Session) -> None:
    """Bascule l'état terminé/en cours de la tâche ciblée par session.arg."""
    for task in TASKS:
        if task["id"] == session.arg:
            task["done"] = not bool(task["done"])
            break
    sync_state()
    await ui.broadcast_render()


@ui.action
async def delete_task(session: Session) -> None:
    """Supprime uniquement la tâche correspondant à session.arg."""
    TASKS[:] = [t for t in TASKS if t["id"] != session.arg]
    sync_state()
    await session.notify("Tâche supprimée.", tone="info")
    await ui.broadcast_render()


@ui.action
async def clear_tasks(session: Session) -> None:
    """Vide toute la liste pour tester la directive @if empty(tasks)."""
    TASKS.clear()
    sync_state()
    await session.notify("Toutes les tâches ont été effacées.", tone="info")
    await ui.broadcast_render()

@ui.action
async def toggle_theme(session: Session) -> None:
    """Bascule entre le mode sombre et le mode clair pour cet utilisateur."""
    current = session.state.get("theme_mode", "light")
    next_mode = "dark" if current != "dark" else "light"
    await session.set_theme(next_mode)
    label = "Mode sombre activé" if next_mode == "dark" else "Mode clair activé"
    await session.notify(label, tone="info")


if __name__ == "__main__":
    ui.run(reload=True)