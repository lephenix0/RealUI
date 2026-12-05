from __future__ import annotations

import sys
from pathlib import Path

# Ajoute le dossier local de l'exemple au `sys.path` pour résoudre le package `actions`
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from actions.orders import router as orders_router
from realui import ui
from realui.session import Session

# Charge le dossier modulaire `ui/` et branche le routeur métier `orders`
ui.load(BASE_DIR / "ui", title="Real UI — SaaS Dashboard")
ui.include(orders_router)


@ui.on_connect
async def init_session(session: Session) -> None:
    """Initialise les données de démonstration propres à chaque session utilisateur."""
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
    session.state.setdefault("last_activity", "2 commandes chargées au démarrage.")
    session.state.setdefault("workspace_name", "Real UI Studio")
    session.state.setdefault("workspace_currency", "EUR")


@ui.action
async def toggle_theme(session: Session) -> None:
    """Bascule entre le thème clair et le thème sombre pour l'utilisateur courant."""
    current = session.state.get("theme_mode", "light")
    next_mode = "dark" if current != "dark" else "light"
    await session.set_theme(next_mode)


if __name__ == "__main__":
    ui.run()
