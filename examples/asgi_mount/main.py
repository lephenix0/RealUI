from __future__ import annotations

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from realui.demo import create_demo_app

# Exemple minimal d'intégration ASGI sous un préfixe `/admin`.
# Équivalent exact avec FastAPI :
#   app = FastAPI()
#   @app.get("/api/health") ...
#   app.mount("/admin", ui.asgi_app())

# Initialise une instance Real UI dédiée au panneau `/admin` depuis l'app de démo embarquée
admin_ui = create_demo_app()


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
