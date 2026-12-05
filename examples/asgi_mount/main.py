from __future__ import annotations

import sys
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from realui import RealUI, Session

# Exemple minimal d'intégration ASGI sous un préfixe `/admin`.
# Équivalent exact avec FastAPI :
#   app = FastAPI()
#   @app.get("/api/health") ...
#   app.mount("/admin", ui.asgi_app())

BASE_DIR = Path(__file__).resolve().parent
SAAS_DIR = BASE_DIR.parent / "saas_dashboard"
if str(SAAS_DIR) not in sys.path:
    sys.path.insert(0, str(SAAS_DIR))

from actions.orders import router as orders_router

# Initialise une instance Real UI dédiée au panneau `/admin`
admin_ui = RealUI()
admin_ui.load(SAAS_DIR / "ui", title="Real UI — Admin Monté (/admin)")
admin_ui.include(orders_router)


@admin_ui.on_connect
async def init_admin_session(session: Session) -> None:
    """Initialise les données de démonstration pour chaque onglet connecté sur `/admin`."""
    default_orders = [
        {
            "id": "ord_1",
            "ref": "CMD-1041",
            "client": "Atelier Nord",
            "amount": "420,00 €",
            "status": "Payée",
            "variant": "success",
        }
    ]
    orders = session.state.setdefault("orders", default_orders)
    session.state.setdefault("orders_count", str(len(orders)))
    session.state.setdefault("next_order_seq", 2)
    session.state.setdefault("active_tab", "overview")
    session.state.setdefault("show_delete_modal", False)
    session.state.setdefault("pending_delete_id", "")
    session.state.setdefault("pending_delete_ref", "")
    session.state.setdefault("last_activity", "Monté sur /admin.")
    session.state.setdefault("workspace_name", "Admin ASGI")
    session.state.setdefault("workspace_currency", "EUR")


@admin_ui.action
async def toggle_theme(session: Session) -> None:
    """Bascule entre le mode clair et le mode sombre dans le sous-montage `/admin`."""
    current = session.state.get("theme_mode", "light")
    next_mode = "dark" if current != "dark" else "light"
    await session.set_theme(next_mode)


async def api_health(_request: Request) -> JSONResponse:
    """Route API JSON parente démontrant la cohabitation avec Real UI sur `/admin`."""
    return JSONResponse({"status": "ok", "mounted_ui": "/admin"})


# Application ASGI parente combinant API JSON et interface Real UI sur `/admin`
app = Starlette(
    routes=[
        Route("/api/health", api_health),
        Mount("/admin", app=admin_ui.asgi_app()),
    ]
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
