from pathlib import Path

from realui import Session, ui

# Charge le fichier d'interface associé
ui.load(Path(__file__).parent / "app.realui", title="Real UI Demo")

# État partagé entre tous les utilisateurs connectés
shared_clicks = 0


@ui.action
async def handle_valider(session: Session) -> None:
    """Lit le champ de l'utilisateur courant et met à jour uniquement son écran."""
    nom = (await session.get_value("user_name")).strip()
    if nom:
        await session.update("welcome_text", text=f"Bonjour {nom} ! (session {session.id})")
        await session.notify(f"Bienvenue {nom} !", tone="success")
    else:
        await session.update("welcome_text", text="Veuillez entrer un nom.")
        await session.notify("Le champ nom est vide.", tone="error")


@ui.action
async def handle_effacer(session: Session) -> None:
    """Réinitialise le champ et le message de l'utilisateur courant."""
    await session.update("user_name", value="")
    await session.update("welcome_text", text="Bienvenue dans Real UI")


@ui.action
async def toggle_help(session: Session) -> None:
    """Affiche ou masque le bloc d'aide uniquement pour cet utilisateur."""
    visible = session.state.get("help_visible", False)
    if visible:
        await session.hide("help_box")
    else:
        await session.show("help_box")
    session.state["help_visible"] = not visible


@ui.action
async def increment_shared(session: Session) -> None:
    """Incrémente le compteur et diffuse la mise à jour à tous les onglets ouverts."""
    global shared_clicks
    shared_clicks += 1
    label = f"{shared_clicks} clic" if shared_clicks == 1 else f"{shared_clicks} clics"
    await ui.broadcast("shared_counter", text=label)


if __name__ == "__main__":
    ui.run(reload=True)