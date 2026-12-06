from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from urllib.parse import quote

from realui import RealUI, Router, SecurityConfig, Session
from realui.compiler import compile_document, compile_screen_fragment
from realui.design.presets import BASE_CSS
from realui.parser import parse_source
from realui.security import (
    SlidingWindowRateLimiter,
    build_security_headers,
    generate_csp_nonce,
    is_origin_allowed,
    resolve_safe_path,
)
from realui.server import create_asgi_app
from realui.session import SessionManager

REPO_ROOT = Path(__file__).resolve().parent.parent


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
    """Client WebSocket ASGI léger sans dépendance réseau ni bibliothèque externe."""

    def __init__(
        self,
        app: Any,
        *,
        path: str = "/_realui/ws",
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
        """Attend le prochain message brut ASGI émis par le serveur."""
        return await asyncio.wait_for(self._from_server.get(), timeout=timeout)

    async def recv_json(self, timeout: float = 2.0) -> dict[str, Any]:
        """Attend le prochain message JSON applicatif émis par le serveur."""
        while True:
            event = await self.recv_event(timeout=timeout)
            if event["type"] == "websocket.send":
                return json.loads(event["text"])
            if event["type"] == "websocket.close":
                raise ConnectionError(f"WebSocket fermé (code={event.get('code')})")

    async def send_text(self, text: str) -> None:
        """Envoie un message texte brut vers le serveur."""
        await self._to_server.put({"type": "websocket.receive", "text": text})

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Envoie un objet JSON sérialisé vers le serveur."""
        await self.send_text(json.dumps(payload))

    async def close(self, code: int = 1000) -> None:
        """Envoie la fermeture WebSocket et attend la fin de la tâche ASGI."""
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


class TestSecurityAndResilience(unittest.TestCase):
    """Suite de tests couvrant le socle de sécurité serveur et la résilience client."""

    def test_resolve_safe_path_blocks_traversal_and_allows_valid_file(self) -> None:
        """Anti-Path Traversal : bloque .., chemins absolus, octets nuls et autorise un fichier valide."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            assets = root / "assets"
            sub = assets / "fonts"
            sub.mkdir(parents=True)
            valid_file = sub / "demo.txt"
            valid_file.write_text("ok", encoding="utf-8")
            outside = root / "secret.txt"
            outside.write_text("secret", encoding="utf-8")

            self.assertEqual(resolve_safe_path(assets, "fonts/demo.txt"), valid_file.resolve())
            self.assertIsNone(resolve_safe_path(assets, "../secret.txt"))
            self.assertIsNone(resolve_safe_path(assets, "../pyproject.toml"))
            self.assertIsNone(resolve_safe_path(assets, "/etc/passwd"))
            self.assertIsNone(resolve_safe_path(assets, "..\\secret"))
            self.assertIsNone(resolve_safe_path(assets, "C:\\Windows\\win.ini"))
            self.assertIsNone(resolve_safe_path(assets, "fonts/demo.txt\x00.png"))
            self.assertIsNone(resolve_safe_path(assets, ""))
            self.assertIsNone(resolve_safe_path(assets, "fonts"))

    def test_http_routes_block_path_traversal(self) -> None:
        """Les routes statiques /_realui/fonts/* et /_realui/assets/* rejettent les traversées."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "secret.txt").write_text("top-secret", encoding="utf-8")
            assets = root / "assets"
            assets.mkdir()
            (assets / "hello.txt").write_text("public-asset", encoding="utf-8")
            ui_file = root / "app.realui"
            ui_file.write_text(
                'screen home {\n  body {\n    title "Test"\n  }\n}\n',
                encoding="utf-8",
            )

            asgi = create_asgi_app(ui_file, actions={}, sessions=SessionManager(), dev_mode=False)

            status_ok, headers_ok, body_ok = asyncio.run(
                _asgi_get(asgi, "/_realui/assets/hello.txt")
            )
            self.assertEqual(status_ok, 200)
            self.assertEqual(body_ok, b"public-asset")
            self.assertEqual(headers_ok.get("x-content-type-options"), "nosniff")

            for bad_path in (
                "/_realui/assets/../secret.txt",
                "/_realui/assets/..%5csecret.txt",
                "/_realui/fonts/../../pyproject.toml",
            ):
                bad_status, _, _ = asyncio.run(_asgi_get(asgi, bad_path))
                self.assertEqual(bad_status, 404, msg=f"Chemin dangereux non bloqué: {bad_path}")

    def test_origin_validation_cswsh(self) -> None:
        """Validation anti-CSWSH sur Origin vs Host, allowed_origins et rejet WebSocket 1008."""
        default_cfg = SecurityConfig()
        self.assertTrue(
            is_origin_allowed("http://127.0.0.1:8000", "127.0.0.1:8000", default_cfg)
        )
        self.assertFalse(
            is_origin_allowed("https://evil.example", "127.0.0.1:8000", default_cfg)
        )
        self.assertFalse(
            is_origin_allowed("http://localhost:8000", "127.0.0.1:8000", default_cfg, dev_mode=False)
        )
        self.assertTrue(
            is_origin_allowed("http://localhost:8000", "127.0.0.1:8000", default_cfg, dev_mode=True)
        )

        strict_cfg = SecurityConfig(allowed_origins={"https://app.example.com"})
        self.assertTrue(
            is_origin_allowed("https://app.example.com", "app.example.com", strict_cfg)
        )
        self.assertFalse(
            is_origin_allowed("https://evil.example", "app.example.com", strict_cfg)
        )
        self.assertFalse(is_origin_allowed(None, "app.example.com", strict_cfg, dev_mode=False))
        self.assertTrue(is_origin_allowed(None, "app.example.com", strict_cfg, dev_mode=True))

        # Test d'intégration ASGI WebSocket : origine malveillante refusée avec code 1008
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        asgi = create_asgi_app(
            ui_dir,
            actions={},
            sessions=SessionManager(),
            dev_mode=False,
            security_config=default_cfg,
        )

        async def _check_ws_reject() -> int:
            async with _AsgiWebSocketClient(
                asgi,
                headers=[
                    (b"host", b"127.0.0.1:8000"),
                    (b"origin", b"https://evil.example"),
                ],
            ) as ws:
                event = await ws.recv_event()
                self.assertEqual(event["type"], "websocket.close")
                return int(event["code"])

        self.assertEqual(asyncio.run(_check_ws_reject()), 1008)

    def test_csp_headers_and_nonces(self) -> None:
        """build_security_headers et compile_document génèrent la CSP et injectent le nonce."""
        cfg = SecurityConfig()
        nonce = generate_csp_nonce()
        self.assertTrue(len(nonce) >= 16)

        headers = build_security_headers(cfg, nonce=nonce)
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertIn("Referrer-Policy", headers)
        self.assertIn("Permissions-Policy", headers)
        csp = headers["Content-Security-Policy"]
        self.assertIn(f"'nonce-{nonce}'", csp)
        self.assertIn("frame-ancestors 'none'", csp)

        html = compile_document(None, dev_mode=False, csp_nonce="testnonce")
        self.assertEqual(html.count('nonce="testnonce"'), 2)
        self.assertIn('id="rui-offline-banner"', html)

        # Vérifie aussi la route HTTP GET /
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        asgi = create_asgi_app(ui_dir, actions={}, sessions=SessionManager(), dev_mode=False)
        status, http_headers, body = asyncio.run(_asgi_get(asgi, "/"))
        self.assertEqual(status, 200)
        self.assertEqual(http_headers.get("x-frame-options"), "DENY")
        self.assertEqual(http_headers.get("x-content-type-options"), "nosniff")
        self.assertIn("script-src 'self' 'nonce-", http_headers.get("content-security-policy", ""))
        self.assertIn(b'id="rui-offline-banner"', body)

    def test_sliding_window_rate_limiter_and_ws_throttle(self) -> None:
        """SlidingWindowRateLimiter bloque au-delà du quota puis réautorise après expiration."""
        now = 100.0
        limiter = SlidingWindowRateLimiter(
            max_events=3, window_seconds=5.0, clock=lambda: now
        )

        self.assertTrue(limiter.allow("s1"))
        self.assertTrue(limiter.allow("s1"))
        self.assertTrue(limiter.allow("s1"))
        self.assertFalse(limiter.allow("s1"))

        now = 105.1
        self.assertTrue(limiter.allow("s1"))
        limiter.clear("s1")
        self.assertTrue(limiter.allow("s1"))

        # Vérification via WebSocket ASGI réel
        calls = 0

        async def ping(_session: Session) -> None:
            nonlocal calls
            calls += 1

        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        cfg = SecurityConfig(rate_limit_max_events=2, rate_limit_window_seconds=10.0)
        asgi = create_asgi_app(
            ui_dir,
            actions={"ping": ping},
            sessions=SessionManager(),
            dev_mode=False,
            security_config=cfg,
        )

        async def _run_throttle() -> list[dict[str, Any]]:
            async with _AsgiWebSocketClient(asgi) as ws:
                accept_ev = await ws.recv_event()
                self.assertEqual(accept_ev["type"], "websocket.accept")
                ready = await ws.recv_json()
                self.assertEqual(ready["type"], "session_ready")

                for _ in range(3):
                    await ws.send_json({"type": "event", "action": "ping", "arg": ""})
                await asyncio.sleep(0.05)

                notices: list[dict[str, Any]] = []
                while not ws._from_server.empty():
                    notices.append(await ws.recv_json())
                return notices

        notices = asyncio.run(_run_throttle())
        self.assertEqual(calls, 2)
        self.assertTrue(
            any(
                m.get("type") == "notify"
                and "Trop de requêtes" in str(m.get("message", ""))
                for m in notices
            )
        )

    def test_authorization_guards_ui_and_router(self) -> None:
        """Les gardes @ui.guard, @router.guard et guard=... bloquent ou autorisent l'action."""
        executed: list[str] = []

        app_ui = RealUI()
        app_ui.load(REPO_ROOT / "examples" / "modular_app" / "ui")
        cfg = app_ui.configure_security(max_active_sessions=42)
        self.assertEqual(cfg.max_active_sessions, 42)

        @app_ui.guard
        def global_auth(session: Session) -> bool:
            return bool(session.state.get("authenticated", False))

        router = Router(prefix="tasks")

        @router.guard
        async def router_role(session: Session, action_name: str) -> bool:
            if action_name == "tasks.delete":
                return session.state.get("role") == "admin"
            return True

        def require_confirm(session: Session) -> bool:
            if not session.state.get("confirmed"):
                raise PermissionError("Confirmation requise")
            return True

        @router.action(guard=require_confirm)
        async def delete(session: Session) -> None:
            executed.append(f"delete:{session.arg}")

        @router.action
        async def list_items(_session: Session) -> None:
            executed.append("list_items")

        @app_ui.action(guard=lambda s: bool(s.state.get("can_ping")))
        async def ping(_session: Session) -> None:
            executed.append("ping")

        app_ui.include(router)

        async def _test_guards() -> None:
            async with _AsgiWebSocketClient(app_ui.asgi_app) as ws:
                self.assertEqual((await ws.recv_event())["type"], "websocket.accept")
                ready = await ws.recv_json()
                self.assertEqual(ready["type"], "session_ready")

                session = app_ui._sessions.all_sessions()[0]

                # 1) Non authentifié -> bloqué par @ui.guard
                await ws.send_json({"type": "event", "action": "tasks.list_items", "arg": ""})
                msg1 = await ws.recv_json()
                self.assertEqual(msg1["type"], "notify")
                self.assertEqual(msg1["tone"], "error")
                self.assertEqual(executed, [])

                # 2) Authentifié mais sans rôle admin -> bloqué par @router.guard
                session.state["authenticated"] = True
                session.state["role"] = "user"
                await ws.send_json({"type": "event", "action": "tasks.delete", "arg": "42"})
                msg2 = await ws.recv_json()
                self.assertEqual(msg2["type"], "notify")
                self.assertEqual(executed, [])

                # 3) Rôle admin mais sans confirmation (PermissionError) -> bloqué
                session.state["role"] = "admin"
                await ws.send_json({"type": "event", "action": "tasks.delete", "arg": "42"})
                msg3 = await ws.recv_json()
                self.assertEqual(msg3["type"], "notify")
                self.assertEqual(executed, [])

                # 4) Tous les gardes satisfaits -> action exécutée
                session.state["confirmed"] = True
                await ws.send_json({"type": "event", "action": "tasks.delete", "arg": "42"})
                await ws.send_json({"type": "event", "action": "tasks.list_items", "arg": ""})
                session.state["can_ping"] = True
                await ws.send_json({"type": "event", "action": "ping", "arg": ""})
                await asyncio.sleep(0.05)

        asyncio.run(_test_guards())
        self.assertEqual(executed, ["delete:42", "list_items", "ping"])

    def test_session_resume_ttl_purge_and_ws_limits(self) -> None:
        """Reprise par jeton, purge TTL, max_active_sessions (1013) et taille max WS (1009)."""

        class _DummyWS:
            async def send_json(self, _payload: dict[str, Any]) -> None:
                return None

        manager = SessionManager()
        s1 = Session(_DummyWS(), initial_screen="create")  # type: ignore[arg-type]
        s1.state["draft"] = "important"
        manager.add(s1)

        self.assertEqual(manager.count, 1)
        self.assertEqual(len(manager.all_sessions()), 1)

        manager.detach(s1, now=100.0)
        self.assertEqual(manager.count, 0)
        self.assertEqual(manager.total_count, 1)
        self.assertEqual(manager.all_sessions(), [])

        self.assertIsNone(manager.resume_session("wrong-token"))
        resumed = manager.resume_session(s1.token, ttl_seconds=300.0, now=200.0)
        self.assertIs(resumed, s1)
        self.assertEqual(resumed.state["draft"], "important")
        self.assertEqual(resumed.current_screen, "create")

        # Après expiration du TTL
        self.assertIsNone(manager.resume_session(s1.token, ttl_seconds=300.0, now=401.0))
        purged = manager.purge_expired(300.0, now=401.0)
        self.assertEqual(purged, [s1.id])
        self.assertEqual(manager.total_count, 0)

        # Test ASGI complet : reprise de session + limite max_active_sessions + max_ws_message_bytes
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        sessions = SessionManager()
        cfg = SecurityConfig(max_active_sessions=1, max_ws_message_bytes=128)

        async def save_note(session: Session) -> None:
            session.state["note"] = session.arg

        asgi = create_asgi_app(
            ui_dir,
            actions={"save_note": save_note},
            sessions=sessions,
            dev_mode=False,
            security_config=cfg,
        )

        async def _test_ws_resume_and_limits() -> None:
            # Connexion initiale -> sauvegarde un état puis se déconnecte
            async with _AsgiWebSocketClient(asgi) as ws1:
                self.assertEqual((await ws1.recv_event())["type"], "websocket.accept")
                ready1 = await ws1.recv_json()
                self.assertFalse(ready1["resumed"])
                token = ready1["token"]

                await ws1.send_json({"type": "event", "action": "save_note", "arg": "memo-1"})
                await ws1.send_json({"type": "navigate", "screen": "create", "push_history": True})
                nav_msg = await ws1.recv_json()
                self.assertEqual(nav_msg["type"], "navigate")
                self.assertEqual(nav_msg["screen"], "create")

            # Pendant la grâce TTL, la limite max_active_sessions=1 bloque un nouvel utilisateur
            async with _AsgiWebSocketClient(asgi) as ws_other:
                ev = await ws_other.recv_event()
                self.assertEqual(ev["type"], "websocket.close")
                self.assertEqual(ev["code"], 1013)

            # Reprise avec le token exact -> état et écran conservés + rendu immédiat
            async with _AsgiWebSocketClient(
                asgi, query_string=f"token={quote(token)}"
            ) as ws2:
                self.assertEqual((await ws2.recv_event())["type"], "websocket.accept")
                ready2 = await ws2.recv_json()
                self.assertTrue(ready2["resumed"])
                self.assertEqual(ready2["token"], token)
                self.assertEqual(ready2["screen"], "create")

                render_msg = await ws2.recv_json()
                self.assertEqual(render_msg["type"], "render")
                self.assertIn("Nouvelle tâche", render_msg["html"])

                active_session = sessions.all_sessions()[0]
                self.assertEqual(active_session.state.get("note"), "memo-1")

                # Envoi d'un message dépassant 128 octets -> fermeture 1009
                await ws2.send_text("x" * 200)
                close_ev = await ws2.recv_event()
                self.assertEqual(close_ev["type"], "websocket.close")
                self.assertEqual(close_ev["code"], 1009)

        asyncio.run(_test_ws_resume_and_limits())

    def test_client_resilience_js_and_css(self) -> None:
        """Vérifie la présence des mécanismes anti-écran blanc dans realui.js et presets.py."""
        js_path = REPO_ROOT / "src" / "realui" / "static" / "realui.js"
        js = js_path.read_text(encoding="utf-8")

        self.assertIn("session_ready", js)
        self.assertIn("rui-session-token", js)
        self.assertIn("rui-offline-banner", js)
        self.assertIn("BACKOFF_STEPS_MS = [500, 1000, 2000, 4000, 5000]", js)
        self.assertIn('window.addEventListener("online"', js)
        self.assertIn('window.addEventListener("offline"', js)
        self.assertIn("Hors-ligne : reconnexion en cours...", js)
        self.assertIn("Connexion rétablie.", js)

        # Seul `renderScreen` (quand un HTML serveur arrive) met à jour `rootEl.innerHTML`
        self.assertEqual(js.count("rootEl.innerHTML"), 1)
        self.assertNotIn('innerHTML = ""', js)

        # Vérifie le CSS du bandeau hors-ligne et du marqueur requis
        self.assertIn(".rui-offline-banner", BASE_CSS)
        self.assertIn(".rui-offline-dot", BASE_CSS)
        self.assertIn("@keyframes ruiPulse", BASE_CSS)
        self.assertIn(".rui-required", BASE_CSS)

    def test_required_asterisk_xss_and_ws_field_size_hardening(self) -> None:
        """
        Vérifie :
          - l'étoile rouge `.rui-required` + `aria-required="true"` uniquement quand `required=true`,
          - l'échappement XSS strict de `<script>alert(1)</script>`,
          - le rejet propre (toast d'erreur sans fermeture WS) d'un champ dépassant `max_field_bytes`,
          - le rate limiting sur rafale d'événements `input`.
        """
        source = (
            'screen form_test {\n'
            '  form id="f" action="submit_form" {\n'
            '    input id="req_in" label="Nom" value="{xss}" required=true\n'
            '    input id="opt_in" label="Optionnel" required=false\n'
            '    textarea id="req_ta" label="Notes" required=true\n'
            '    select id="req_sel" label="Statut" required=true {\n'
            '      option "OK" value="ok"\n'
            '    }\n'
            '  }\n'
            '}\n'
        )
        doc = parse_source(source, strict=True)
        html_out, _ = compile_screen_fragment(
            doc, "form_test", context={"xss": "<script>alert(1)</script>"}
        )

        # Exactement 3 astérisques rouges (pour req_in, req_ta, req_sel, pas opt_in)
        self.assertEqual(
            html_out.count('<span class="rui-required" aria-hidden="true">*</span>'), 3
        )
        self.assertEqual(html_out.count('aria-required="true"'), 3)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_out)
        self.assertNotIn("<script>", html_out)

        # Durcissement WebSocket : champ unitaire > max_field_bytes + flood sur `input`
        executed: list[str] = []

        async def submit_form(session: Session) -> None:
            executed.append(str(session.form_data.get("req_in", "")))

        with tempfile.TemporaryDirectory() as tmpdir:
            ui_path = Path(tmpdir) / "app.realui"
            ui_path.write_text(source, encoding="utf-8")

            cfg = SecurityConfig(
                max_ws_message_bytes=65_536,
                max_field_bytes=64,
                rate_limit_max_events=3,
                rate_limit_window_seconds=10.0,
            )
            asgi = create_asgi_app(
                ui_path,
                actions={"submit_form": submit_form},
                sessions=SessionManager(),
                dev_mode=False,
                security_config=cfg,
            )

            async def _run() -> tuple[list[dict[str, Any]], list[str]]:
                async with _AsgiWebSocketClient(asgi) as ws:
                    self.assertEqual((await ws.recv_event())["type"], "websocket.accept")
                    ready = await ws.recv_json()
                    self.assertEqual(ready["type"], "session_ready")

                    # 1) Champ de formulaire surdimensionné -> toast erreur, session reste ouverte
                    await ws.send_json(
                        {
                            "type": "event",
                            "action": "submit_form",
                            "arg": "",
                            "values": {"req_in": "A" * 120},
                        }
                    )
                    err1 = await ws.recv_json()

                    # 2) Soumission valide juste après -> l'action passe normalement
                    await ws.send_json(
                        {
                            "type": "event",
                            "action": "submit_form",
                            "arg": "",
                            "values": {"req_in": "Valide"},
                        }
                    )

                    # 3) Rafale d'événements `input` dépassant le quota (3) -> toast rate limit
                    for i in range(4):
                        await ws.send_json(
                            {"type": "input", "target": "req_in", "value": f"v{i}"}
                        )
                    await asyncio.sleep(0.05)

                    notices: list[dict[str, Any]] = [err1]
                    while not ws._from_server.empty():
                        notices.append(await ws.recv_json())
                    return notices, executed

            notices, actions_ran = asyncio.run(_run())
            self.assertEqual(actions_ran, ["Valide"])
            self.assertTrue(
                any(
                    "Saisie trop volumineuse" in str(m.get("message", ""))
                    for m in notices
                )
            )
            self.assertTrue(
                any("Trop de requêtes" in str(m.get("message", "")) for m in notices)
            )


if __name__ == "__main__":
    unittest.main()
