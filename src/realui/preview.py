from __future__ import annotations

from pathlib import Path

from realui.api import RealUI
from realui.session import Session


def create_preview_app(path: str | Path, *, title: str | None = None) -> RealUI:
    """
    Crée une application `RealUI` autonome pour prévisualiser un fichier `.realui`
    ou un dossier modulaire `ui/` sans aucun backend Python requis.
    Fournit un état initial sûr, la bascule de thème (`toggle_theme`) et un repli
    informatif pour toute action non encore branchée côté serveur.
    """
    target = Path(path).resolve()
    app = RealUI()
    resolved_title = title or (
        f"Real UI Aperçu — {target.name}"
        if target.is_dir()
        else f"Real UI Aperçu — {target.stem}"
    )
    app.load(target, title=resolved_title)

    # Valeurs de repli pour que les variables courantes s'affichent proprement sans backend
    app.state.update(
        {
            "page_title": resolved_title,
            "total_label": "0 élément",
            "tasks": [],
            "orders": [],
            "orders_count": "0",
            "active_tab": "overview",
            "show_delete_modal": False,
        }
    )

    @app.action
    async def toggle_theme(session: Session) -> None:
        """Bascule instantanément le thème clair/sombre pendant la prévisualisation."""
        current = session.state.get("theme_mode", "light")
        next_mode = "dark" if current != "dark" else "light"
        await session.set_theme(next_mode)

    async def _preview_fallback(session: Session, action_name: str) -> None:
        """Informe l'utilisateur lorsqu'une action n'a pas encore de backend Python."""
        await session.notify(
            f"Mode aperçu : action '{action_name}' non encore connectée au backend.",
            tone="info",
        )

    app.set_fallback_action(_preview_fallback)
    return app
