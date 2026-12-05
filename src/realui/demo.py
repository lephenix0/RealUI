from __future__ import annotations

import importlib.resources as pkg_resources
from pathlib import Path

from realui.api import RealUI
from realui.design import VALID_PRESETS
from realui.router import Router
from realui.session import Session

# Extrait déclaratif affiché dans l'onglet « Code .realui » de la vitrine
_DEMO_CODE_PREVIEW = (
    'tabs id="demo_tabs" active="{active_tab}" action="orders.switch_tab" {\n'
    '  tab id="overview" label="Vue d\'ensemble" badge="{orders_count}" {\n'
    '    table id="demo_orders_table" striped=true hover=true {\n'
    '      @for item in orders {\n'
    '        table_row { cell "{item.ref}" ; cell "{item.client}" }\n'
    "      }\n"
    "    }\n"
    "  }\n"
    "}"
)


def create_demo_app(*, preset: str | None = None) -> RealUI:
    """
    Construit l'application vitrine SaaS directement depuis les ressources embarquées
    (`src/realui/demo_app/ui`), sans écrire aucun fichier dans le dossier courant.
    """
    if preset is not None and preset not in VALID_PRESETS:
        choices = ", ".join(sorted(VALID_PRESETS))
        raise ValueError(f"Preset inconnu : {preset!r} (valeurs autorisées : {choices}).")

    demo_ui_ref = pkg_resources.files("realui").joinpath("demo_app", "ui")
    demo_ui_dir = Path(str(demo_ui_ref)).resolve()

    app = RealUI()
    app.load(demo_ui_dir, title="Real UI — Démo SaaS")
    if preset is not None:
        app.set_theme_overrides(preset=preset)

    initial_preset = preset or "linear"
    orders_router = Router(prefix="orders")

    def _sync_counters(session: Session) -> None:
        orders = session.state.get("orders", [])
        session.state["orders_count"] = str(len(orders))

    @orders_router.action
    async def switch_tab(session: Session, arg: str = "") -> None:
        """Synchronise l'onglet actif de la démo côté session."""
        if arg:
            session.state["active_tab"] = arg
            session.state["last_activity"] = f"Consultation de l'onglet « {arg} »."

    @orders_router.action
    async def add_sample(session: Session) -> None:
        """Ajoute une commande de démonstration dans le tableau interactif."""
        orders: list[dict[str, str]] = session.state.setdefault("orders", [])
        seq = int(session.state.get("next_order_seq", len(orders) + 1))
        session.state["next_order_seq"] = seq + 1
        orders.insert(
            0,
            {
                "id": f"ord_{seq}",
                "ref": f"CMD-{1040 + seq}",
                "client": f"Client Démo #{seq}",
                "amount": f"{180 + seq * 40},00 €",
                "status": "Payée" if seq % 2 == 0 else "En attente",
                "variant": "success" if seq % 2 == 0 else "primary",
            },
        )
        _sync_counters(session)
        session.state["last_activity"] = f"Commande CMD-{1040 + seq} ajoutée."
        await session.render()
        await session.notify("Commande de démonstration ajoutée.", tone="success")

    @orders_router.action
    async def ask_delete(session: Session, arg: str = "") -> None:
        """Ouvre la modale de confirmation pour la commande sélectionnée."""
        orders: list[dict[str, str]] = session.state.get("orders", [])
        target = next((o for o in orders if o["id"] == arg), None)
        if target is None:
            return
        session.state["pending_delete_id"] = arg
        session.state["pending_delete_ref"] = target["ref"]
        session.state["show_delete_modal"] = True
        await session.render()

    @orders_router.action
    async def close_modal(session: Session) -> None:
        """Ferme la modale de confirmation sans supprimer de commande."""
        session.state["show_delete_modal"] = False
        session.state["pending_delete_id"] = ""
        session.state["pending_delete_ref"] = ""
        await session.render()

    @orders_router.action
    async def confirm_delete(session: Session) -> None:
        """Supprime la commande sélectionnée et ferme la modale."""
        target_id = str(session.state.get("pending_delete_id", ""))
        target_ref = str(session.state.get("pending_delete_ref", ""))
        orders: list[dict[str, str]] = session.state.get("orders", [])
        session.state["orders"] = [o for o in orders if o["id"] != target_id]
        session.state["show_delete_modal"] = False
        session.state["pending_delete_id"] = ""
        session.state["pending_delete_ref"] = ""
        _sync_counters(session)
        if target_ref:
            session.state["last_activity"] = f"Commande {target_ref} supprimée."
        await session.render()
        await session.notify("Commande supprimée.", tone="info")

    @orders_router.action
    async def save_settings(session: Session) -> None:
        """Enregistre les préférences de l'espace de démonstration."""
        values = await session.get_values("workspace_name", "workspace_currency")
        name = str(values["workspace_name"]).strip()
        if not name:
            await session.notify("Le nom de l'espace ne peut pas être vide.", tone="error")
            return
        session.state["workspace_name"] = name
        session.state["workspace_currency"] = str(values["workspace_currency"])
        await session.notify("Paramètres de démo enregistrés.", tone="success")

    @orders_router.action
    async def set_preset(session: Session, arg: str = "") -> None:
        """Permet de basculer de preset visuel en direct dans la vitrine de démonstration."""
        if arg not in VALID_PRESETS:
            return
        app.set_theme_overrides(preset=arg)
        session.state["active_preset"] = arg
        await session.render()
        await session.notify(f"Preset visuel appliqué : {arg}", tone="info")

    app.include(orders_router)

    @app.on_connect
    async def init_demo_session(session: Session) -> None:
        """Initialise les données de démonstration propres à chaque onglet connecté."""
        default_orders = [
            {
                "id": "ord_1",
                "ref": "CMD-1041",
                "client": "Atelier Nord",
                "amount": "420,00 €",
                "status": "Payée",
                "variant": "success",
            },
            {
                "id": "ord_2",
                "ref": "CMD-1042",
                "client": "Studio Horizon",
                "amount": "890,00 €",
                "status": "En attente",
                "variant": "primary",
            },
        ]
        orders = session.state.setdefault("orders", default_orders)
        session.state.setdefault("orders_count", str(len(orders)))
        session.state.setdefault("next_order_seq", 3)
        session.state.setdefault("active_tab", "overview")
        session.state.setdefault("show_delete_modal", False)
        session.state.setdefault("pending_delete_id", "")
        session.state.setdefault("pending_delete_ref", "")
        session.state.setdefault("last_activity", "2 commandes chargées dans la démo.")
        session.state.setdefault("code_preview", _DEMO_CODE_PREVIEW)
        session.state.setdefault("active_preset", initial_preset)
        session.state.setdefault("workspace_name", "Real UI Démo")
        session.state.setdefault("workspace_currency", "EUR")

    @app.action
    async def toggle_theme(session: Session) -> None:
        """Bascule le mode clair/sombre dans la démo."""
        current = session.state.get("theme_mode", "light")
        next_mode = "dark" if current != "dark" else "light"
        await session.set_theme(next_mode)

    return app
