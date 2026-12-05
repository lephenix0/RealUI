from __future__ import annotations

from realui import Router
from realui.session import Session

# Routeur métier dédié à la gestion des commandes et des paramètres SaaS
router = Router(prefix="orders")


def _sync_counters(session: Session) -> None:
    """Met à jour les compteurs dérivés affichés dans les badges de navigation et d'onglets."""
    orders = session.state.get("orders", [])
    session.state["orders_count"] = str(len(orders))


@router.action
async def switch_tab(session: Session, arg: str = "") -> None:
    """Synchronise l'onglet actif côté serveur lors du clic sur un onglet."""
    if arg:
        session.state["active_tab"] = arg
        session.state["last_activity"] = f"Consultation de l'onglet « {arg} »."


@router.action
async def add_sample(session: Session) -> None:
    """Ajoute une commande de démonstration dans le tableau et met à jour la vue."""
    orders: list[dict[str, str]] = session.state.setdefault("orders", [])
    next_idx = int(session.state.get("next_order_seq", len(orders) + 1))
    session.state["next_order_seq"] = next_idx + 1
    orders.insert(
        0,
        {
            "id": f"ord_{next_idx}",
            "ref": f"CMD-{1040 + next_idx}",
            "client": f"Client Studio #{next_idx}",
            "amount": f"{190 + next_idx * 35},00 €",
            "status": "Payée" if next_idx % 2 == 0 else "En attente",
            "variant": "success" if next_idx % 2 == 0 else "primary",
        },
    )
    _sync_counters(session)
    session.state["last_activity"] = f"Commande CMD-{1040 + next_idx} créée."
    await session.render()
    await session.notify("Nouvelle commande ajoutée.", tone="success")


@router.action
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


@router.action
async def close_modal(session: Session) -> None:
    """Ferme la modale de confirmation sans modifier les commandes."""
    session.state["show_delete_modal"] = False
    session.state["pending_delete_id"] = ""
    session.state["pending_delete_ref"] = ""
    await session.render()


@router.action
async def confirm_delete(session: Session) -> None:
    """Supprime la commande confirmée puis ferme la modale."""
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


@router.action
async def save_settings(session: Session) -> None:
    """Enregistre les préférences de l'espace de travail saisies dans `settings`."""
    values = await session.get_values("workspace_name", "workspace_currency")
    name = str(values["workspace_name"]).strip()
    if not name:
        await session.notify("Le nom de l'espace ne peut pas être vide.", tone="error")
        return
    session.state["workspace_name"] = name
    session.state["workspace_currency"] = str(values["workspace_currency"])
    await session.notify("Paramètres enregistrés.", tone="success")
