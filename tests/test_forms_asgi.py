from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from realui import RealUI, Session
from realui.compiler import compile_document, compile_screen_fragment
from realui.design import build_stylesheet
from realui.ir import UINode, evaluate_screen
from realui.parser import RealUISyntaxError, parse_source

# Racine du dépôt local Real UI
REPO_ROOT = Path(__file__).resolve().parent.parent


def _collect_nodes(node: UINode | None) -> list[UINode]:
    """Parcourt récursivement un `UINode` et retourne tous ses nœuds à plat."""
    if node is None:
        return []
    found = [node]
    for child in node.children:
        found.extend(_collect_nodes(child))
    return found


async def _asgi_get(
    app: Any, path: str, *, headers: list[tuple[bytes, bytes]] | None = None
) -> tuple[int, dict[str, str], bytes]:
    """Exécute une requête HTTP GET directement contre l'application ASGI."""
    status_code = 500
    resp_headers: dict[str, str] = {}
    body_chunks: list[bytes] = []

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": headers or [(b"host", b"127.0.0.1:8000")],
        "client": ("127.0.0.1", 12345),
        "server": ("127.0.0.1", 8000),
    }

    sent_request = False
    disconnect_event = asyncio.Event()

    async def receive() -> dict[str, Any]:
        nonlocal sent_request
        if not sent_request:
            sent_request = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await disconnect_event.wait()
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = int(message["status"])
            for k, v in message.get("headers", []):
                resp_headers[k.decode("latin1").lower()] = v.decode("latin1")
        elif message["type"] == "http.response.body":
            body_chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return status_code, resp_headers, b"".join(body_chunks)


class _AsgiWebSocketClient:
    """Client WebSocket ASGI léger sans dépendance externe (`httpx2`)."""

    def __init__(
        self,
        app: Any,
        *,
        path: str = "/ws",
        query_string: str = "",
        headers: list[tuple[bytes, bytes]] | None = None,
    ) -> None:
        self._app = app
        self._to_server: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._from_server: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None
        self._scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "scheme": "ws",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query_string.encode("ascii"),
            "headers": headers
            if headers is not None
            else [
                (b"host", b"127.0.0.1:8000"),
                (b"origin", b"http://127.0.0.1:8000"),
            ],
            "client": ("127.0.0.1", 12345),
            "server": ("127.0.0.1", 8000),
            "subprotocols": [],
        }

    async def __aenter__(self) -> _AsgiWebSocketClient:
        async def receive() -> dict[str, Any]:
            return await self._to_server.get()

        async def send(message: dict[str, Any]) -> None:
            await self._from_server.put(message)

        self._task = asyncio.create_task(self._app(self._scope, receive, send))
        await self._to_server.put({"type": "websocket.connect"})
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.close()

    async def recv_event(self, timeout: float = 2.0) -> dict[str, Any]:
        """Attend le prochain événement ASGI émis par le serveur."""
        return await asyncio.wait_for(self._from_server.get(), timeout=timeout)

    async def recv_json(self, timeout: float = 2.0) -> dict[str, Any]:
        """Attend le prochain message JSON applicatif émis par le serveur."""
        while True:
            event = await self.recv_event(timeout=timeout)
            if event["type"] == "websocket.send":
                return json.loads(event["text"])
            if event["type"] == "websocket.close":
                raise ConnectionError(f"WebSocket fermé (code={event.get('code')})")

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Envoie un objet JSON sérialisé vers le serveur."""
        await self._to_server.put(
            {"type": "websocket.receive", "text": json.dumps(payload)}
        )

    async def close(self, code: int = 1000) -> None:
        """Ferme proprement le WebSocket et attend la tâche ASGI."""
        if self._task is not None and not self._task.done():
            await self._to_server.put({"type": "websocket.disconnect", "code": code})
            try:
                await asyncio.wait_for(self._task, timeout=2.0)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass


FORM_SAMPLE_SOURCE = """
theme {
  preset: "linear"
  font: "inter"
}

screen invoice_edit {
  body layout="column" gap=4 padding="lg" {
    form id="invoice_form" action="invoices.create" {
      input id="client" label="Client" placeholder="Nom du client" value="{form.client}" required=true error="{errors.client}"
      select id="status" label="Statut" value="{form.status}" error="{errors.status}" {
        option "Brouillon" value="draft"
        option "Payée" value="paid"
        option "En retard" value="late"
      }
      textarea id="notes" label="Notes" placeholder="Remarques internes..." rows=4 value="{form.notes}" error="{errors.notes}"
      checkbox "Envoyer le reçu par email" id="send_email" checked="{form.send_email}"
      switch "Activer les rappels automatiques" id="auto_remind" checked="{form.auto_remind}"
      row align="end" {
        button "Enregistrer" type="submit" variant="primary"
      }
    }
  }
}
""".strip() + "\n"


class TestFormsAndAsgiMount(unittest.TestCase):
    """Tests complets pour les formulaires groupés et le montage ASGI natif sous préfixe."""

    def test_form_controls_validation_accepts_valid_and_rejects_invalid(self) -> None:
        """Valide la syntaxe complète des formulaires et vérifie le rejet des cas invalides."""
        doc = parse_source(FORM_SAMPLE_SOURCE, strict=True)
        self.assertIn("invoice_edit", doc.screens)

        invalid_cases = [
            # `select` contenant autre chose qu'`option`
            (
                'screen s {\n  select id="st" {\n    text "Interdit"\n  }\n}\n',
                "option",
            ),
            # `textarea` sans `id`
            (
                'screen s {\n  textarea placeholder="Sans ID"\n}\n',
                "id",
            ),
            # `select` sans `id`
            (
                'screen s {\n  select {\n    option "A" value="a"\n  }\n}\n',
                "id",
            ),
            # `checkbox` sans `id`
            (
                'screen s {\n  checkbox "Accepter"\n}\n',
                "id",
            ),
            # `switch` sans `id`
            (
                'screen s {\n  switch "Activer"\n}\n',
                "id",
            ),
            # `button.type` invalide
            (
                'screen s {\n  button "Ok" type="invalid"\n}\n',
                "type",
            ),
        ]

        for source, expected in invalid_cases:
            with self.assertRaises(RealUISyntaxError) as ctx:
                parse_source(source, strict=True)
            self.assertIn(expected, ctx.exception.message)

    def test_pure_json_ir_for_forms_and_select_options(self) -> None:
        """Vérifie la pureté JSON de l'IR, `checked`, `required`, `disabled`, `rows` et `option.selected`."""
        doc = parse_source(FORM_SAMPLE_SOURCE, strict=True)
        ctx = {
            "form": {
                "client": "Acme",
                "status": "paid",
                "notes": "Facture urgente",
                "send_email": True,
                "auto_remind": False,
            },
            "errors": {
                "client": "",
                "status": "",
                "notes": "Trop court",
            },
        }
        screen_ir = evaluate_screen(doc, "invoice_edit", context=ctx)
        serialized = json.dumps(screen_ir.to_dict(), ensure_ascii=False)
        self.assertNotIn("<form", serialized)

        nodes = _collect_nodes(screen_ir.root)
        client_node = next(n for n in nodes if n.id == "client")
        self.assertIs(client_node.props["required"], True)
        self.assertIs(client_node.props["disabled"], False)

        textarea_node = next(n for n in nodes if n.id == "notes")
        self.assertEqual(textarea_node.props["rows"], 4)

        checkbox_node = next(n for n in nodes if n.id == "send_email")
        self.assertIs(checkbox_node.props["checked"], True)

        switch_node = next(n for n in nodes if n.id == "auto_remind")
        self.assertIs(switch_node.props["checked"], False)

        select_node = next(n for n in nodes if n.type == "select")
        opt_selected = [
            (c.props["value"], c.props["selected"])
            for c in select_node.children
            if c.type == "option"
        ]
        self.assertEqual(
            opt_selected,
            [("draft", False), ("paid", True), ("late", False)],
        )

    def test_html_compilation_csp_and_xss_escaping_for_forms(self) -> None:
        """Vérifie le rendu HTML sécurisé, l'échappement XSS et l'absence de JS inline."""
        doc = parse_source(FORM_SAMPLE_SOURCE, strict=True)
        xss = '<script>alert(1)</script>" onmouseover="alert(2)'
        ctx = {
            "form": {
                "client": xss,
                "status": "paid",
                "notes": xss,
                "send_email": True,
                "auto_remind": True,
            },
            "errors": {
                "client": xss,
                "status": "",
                "notes": "",
            },
        }

        html_frag, css = compile_screen_fragment(doc, "invoice_edit", context=ctx)
        self.assertIn('<form id="invoice_form"', html_frag)
        self.assertIn('data-rui-form="1"', html_frag)
        self.assertIn("<select ", html_frag)
        self.assertIn("<textarea ", html_frag)
        self.assertIn('role="switch"', html_frag)
        self.assertIn("rui-field-error", html_frag)
        self.assertIn("rui-field-invalid", html_frag)
        self.assertIn('type="submit"', html_frag)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_frag)

        # Conformité CSP stricte : zéro attribut JS inline ni balise script
        lowered = html_frag.lower()
        self.assertNotIn("onsubmit=", lowered)
        self.assertNotIn("onchange=", lowered)
        self.assertNotIn("onclick=", lowered)
        self.assertNotIn("<script", lowered)

        # Vérifie aussi la présence des classes CSS formulaires dans le preset linear
        linear_css = build_stylesheet({"preset": "linear"}, {})
        for cls in (".rui-form", ".rui-textarea", ".rui-select", ".rui-switch", ".rui-field-error"):
            self.assertIn(cls, linear_css)

    def test_websocket_grouped_form_submission_and_guards(self) -> None:
        """
        Vérifie la soumission groupée via WebSocket :
          - `values` remplit `session.form_data`, `session.get_value(...)` et `session.get_bool(...)`,
          - les gardes `@ui.guard` bloquent puis autorisent normalement l'action de formulaire,
          - un message `input` met à jour `session.values` immédiatement.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            ui_file = Path(tmpdir) / "app.realui"
            ui_file.write_text(FORM_SAMPLE_SOURCE, encoding="utf-8")

            captured: dict[str, Any] = {}
            app_ui = RealUI()
            app_ui.load(ui_file)

            @app_ui.guard
            def require_auth(session: Session) -> bool:
                return bool(session.state.get("auth"))

            @app_ui.action(name="invoices.create")
            async def create_invoice(session: Session) -> None:
                captured["client"] = await session.get_value("client")
                captured["status"] = await session.get_value("status")
                captured["send_email"] = session.get_bool("send_email")
                captured["auto_remind"] = session.get_bool("auto_remind")
                captured["form_data"] = dict(session.form_data)
                await session.notify("Facture enregistrée.", tone="success")

            async def _run_ws() -> tuple[dict[str, Any], dict[str, Any]]:
                async with _AsgiWebSocketClient(app_ui.asgi_app) as ws:
                    self.assertEqual((await ws.recv_event())["type"], "websocket.accept")
                    ready = await ws.recv_json()
                    self.assertEqual(ready["type"], "session_ready")

                    session = app_ui._sessions.all_sessions()[0]

                    # 1) Bloqué par @ui.guard avant authentification
                    await ws.send_json(
                        {
                            "type": "event",
                            "event": "submit",
                            "action": "invoices.create",
                            "values": {"client": "Acme", "status": "paid", "send_email": True},
                        }
                    )
                    denied = await ws.recv_json()

                    # 2) Synchronisation `input` puis soumission autorisée
                    session.state["auth"] = True
                    await ws.send_json({"type": "input", "target": "auto_remind", "value": True})
                    await asyncio.sleep(0.02)
                    self.assertIs(session.get_bool("auto_remind"), True)

                    await ws.send_json(
                        {
                            "type": "event",
                            "event": "submit",
                            "action": "invoices.create",
                            "values": {
                                "client": "Acme",
                                "status": "paid",
                                "send_email": True,
                                "auto_remind": False,
                            },
                        }
                    )
                    allowed = await ws.recv_json()
                    return denied, allowed

            denied_msg, allowed_msg = asyncio.run(_run_ws())
            self.assertEqual(denied_msg["tone"], "error")
            self.assertEqual(allowed_msg["tone"], "success")
            self.assertEqual(captured["client"], "Acme")
            self.assertEqual(captured["status"], "paid")
            self.assertIs(captured["send_email"], True)
            self.assertIs(captured["auto_remind"], False)
            self.assertEqual(
                captured["form_data"],
                {
                    "client": "Acme",
                    "status": "paid",
                    "send_email": True,
                    "auto_remind": False,
                },
            )

    def test_asgi_mount_under_admin_prefix(self) -> None:
        """
        Vérifie le montage natif `Mount("/admin", app=ui.asgi_app())` dans Starlette :
          - `/api/health` (route parente) -> 200
          - `/admin/` -> 200 avec `data-base-path="/admin"`, `/admin/_realui/realui.js` et `/admin/_realui/fonts/`
          - `/admin/_realui/realui.js` -> 200
          - WebSocket `/admin/ws` -> accepté, `@ui.on_connect` + `session_ready` + `event` OK
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            ui_file = Path(tmpdir) / "app.realui"
            ui_file.write_text(FORM_SAMPLE_SOURCE, encoding="utf-8")

            mounted_ui = RealUI()
            mounted_ui.load(ui_file, title="Admin Monté")

            @mounted_ui.on_connect
            async def on_conn(session: Session) -> None:
                session.state["form"] = {
                    "client": "Initial",
                    "status": "draft",
                    "notes": "",
                    "send_email": False,
                    "auto_remind": False,
                }
                session.state["errors"] = {"client": "", "status": "", "notes": ""}

            @mounted_ui.action(name="invoices.create")
            async def save_invoice(session: Session) -> None:
                name = await session.get_value("client")
                await session.notify(f"Sauvé:{name}", tone="success")

            async def health(_request: Request) -> JSONResponse:
                return JSONResponse({"status": "ok"})

            parent_app = Starlette(
                routes=[
                    Route("/api/health", health),
                    Mount("/admin", app=mounted_ui.asgi_app()),
                ]
            )

            # 1) Route parente
            h_status, _, h_body = asyncio.run(_asgi_get(parent_app, "/api/health"))
            self.assertEqual(h_status, 200)
            self.assertEqual(json.loads(h_body.decode("utf-8")), {"status": "ok"})

            # 2) Page racine montée sous `/admin/`
            a_status, _, a_body = asyncio.run(_asgi_get(parent_app, "/admin/"))
            self.assertEqual(a_status, 200)
            html_str = a_body.decode("utf-8")
            self.assertIn('data-base-path="/admin"', html_str)
            self.assertIn('/admin/_realui/realui.js', html_str)
            self.assertIn('/admin/_realui/logo.svg', html_str)
            self.assertIn('/admin/_realui/fonts/', html_str)

            # 3) Script client servi sous `/admin/_realui/realui.js`
            js_status, _, js_body = asyncio.run(
                _asgi_get(parent_app, "/admin/_realui/realui.js")
            )
            self.assertEqual(js_status, 200)
            self.assertIn(b"BASE_PATH", js_body)

            # 4) WebSocket monté sur `/admin/ws`
            async def _ws_admin() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
                async with _AsgiWebSocketClient(parent_app, path="/admin/ws") as ws:
                    self.assertEqual((await ws.recv_event())["type"], "websocket.accept")
                    render_msg = await ws.recv_json()
                    ready_msg = await ws.recv_json()

                    await ws.send_json(
                        {
                            "type": "event",
                            "event": "submit",
                            "action": "invoices.create",
                            "values": {"client": "MontageOK"},
                        }
                    )
                    notify_msg = await ws.recv_json()
                    return render_msg, ready_msg, notify_msg

            render_msg, ready_msg, notify_msg = asyncio.run(_ws_admin())
            self.assertEqual(render_msg["type"], "render")
            self.assertEqual(ready_msg["type"], "session_ready")
            self.assertEqual(notify_msg["type"], "notify")
            self.assertEqual(notify_msg["message"], "Sauvé:MontageOK")

    def test_editor_grammars_synchronized_and_include_new_tags(self) -> None:
        """Vérifie que les deux grammaires TextMate sont identiques et incluent tous les nouveaux tags."""
        ext_a = (
            REPO_ROOT / "editors" / "vscode-realui" / "syntaxes" / "realui.tmLanguage.json"
        ).read_text(encoding="utf-8")
        ext_b = (
            REPO_ROOT / "src" / "realui" / "editor_extension" / "syntaxes" / "realui.tmLanguage.json"
        ).read_text(encoding="utf-8")

        self.assertEqual(ext_a, ext_b)
        grammar = json.loads(ext_a)
        struct_match = grammar["repository"]["structure-tags"]["patterns"][0]["match"]
        ctrl_match = grammar["repository"]["control-tags"]["patterns"][0]["match"]

        for tag in ("form", "select"):
            self.assertIn(tag, struct_match)
        for tag in ("option", "checkbox", "switch", "textarea"):
            self.assertIn(tag, ctrl_match)

    def test_asgi_mount_example_imports_cleanly(self) -> None:
        """Vérifie l'import propre de `examples/asgi_mount/main.py` et ses routes montées."""
        main_path = REPO_ROOT / "examples" / "asgi_mount" / "main.py"
        spec = importlib.util.spec_from_file_location("asgi_mount_main", main_path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None

        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        finally:
            sys.modules.pop("actions.orders", None)
            sys.modules.pop("actions", None)

        h_status, _, _ = asyncio.run(_asgi_get(module.app, "/api/health"))
        self.assertEqual(h_status, 200)
        a_status, _, a_body = asyncio.run(_asgi_get(module.app, "/admin/"))
        self.assertEqual(a_status, 200)
        self.assertIn(b'data-base-path="/admin"', a_body)


if __name__ == "__main__":
    unittest.main()
