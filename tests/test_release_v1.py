from __future__ import annotations

import asyncio
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any
from unittest.mock import patch

from realui import RealUI, __version__
from realui import cli as realui_cli
from realui.compiler import compile_screen_fragment
from realui.demo import create_demo_app
from realui.design import build_stylesheet
from realui.ir import UINode, evaluate_screen
from realui.parser import parse_source
from realui.project import load_project
from realui.reloader import push_ui_update
from realui.scaffolding import setup_editor
from realui.server import create_asgi_app
from realui.session import Session, SessionManager
from realui.shortcuts import TerminalShortcuts

# Racine du dépôt local Real UI
REPO_ROOT = Path(__file__).resolve().parent.parent


def _collect_nodes(node: UINode | None) -> list[UINode]:
    """Parcourt récursivement un `UINode` et retourne la liste à plat de tous les nœuds."""
    if node is None:
        return []
    found = [node]
    for child in node.children:
        found.extend(_collect_nodes(child))
    return found


class _FakeSession:
    """Session minimale en mémoire pour tester les actions `create_demo_app()` sans socket."""

    def __init__(self) -> None:
        self.state: dict[str, Any] = {}
        self.values: dict[str, Any] = {}
        self.form_data: dict[str, Any] = {}
        self.current_screen: str | None = "dashboard"
        self.arg: str = ""
        self.navigations: list[str] = []
        self.notifications: list[tuple[str, str]] = []
        self.renders: int = 0

    async def get_value(self, target_id: str, _timeout: float = 3.0) -> Any:
        if target_id in self.form_data:
            return self.form_data[target_id]
        return self.values.get(target_id, "")

    def get_bool(self, target_id: str, default: bool = False) -> bool:
        val = self.form_data.get(target_id, self.values.get(target_id, default))
        return bool(val)

    async def render(self) -> None:
        self.renders += 1

    async def navigate(self, screen_name: str) -> None:
        self.current_screen = screen_name
        self.navigations.append(screen_name)

    async def notify(self, message: str, tone: str = "info") -> None:
        self.notifications.append((message, tone))


class TestReleaseV1(unittest.TestCase):
    """Tests de validation finale de la release `v1.0.0`."""

    def test_branchless_logo_svg_unified_and_png_128x128(self) -> None:
        """
        Vérifie que `logo.svg` et les deux copies `realui.svg` sont identiques, valides XML,
        sans tige ni dégradé de tige, et que `icon.png` mesure exactement 128 x 128 px.
        """
        svg_paths = (
            REPO_ROOT / "src" / "realui" / "static" / "logo.svg",
            REPO_ROOT / "editors" / "vscode-realui" / "icons" / "realui.svg",
            REPO_ROOT / "src" / "realui" / "editor_extension" / "icons" / "realui.svg",
        )
        contents = [p.read_text(encoding="utf-8") for p in svg_paths]
        self.assertEqual(contents[0], contents[1])
        self.assertEqual(contents[0], contents[2])

        # Vérifie que le SVG est valide et ne contient plus la tige du bas
        root = ET.fromstring(contents[0])
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("rui-flower-grad", contents[0])
        self.assertNotIn("rui-stem-grad", contents[0])
        self.assertNotIn('height="18.5"', contents[0])

        png_paths = (
            REPO_ROOT / "editors" / "vscode-realui" / "icons" / "icon.png",
            REPO_ROOT / "src" / "realui" / "editor_extension" / "icons" / "icon.png",
        )
        for p in png_paths:
            raw = p.read_bytes()
            self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(raw[12:16], b"IHDR")
            width, height = struct.unpack("!II", raw[16:24])
            self.assertEqual((width, height), (128, 128))

    def test_code_component_validation_ir_html_css_js_and_grammar(self) -> None:
        """Vérifie le composant `code` de bout en bout (validation, IR, HTML CSP-safe, CSS, JS, grammaire)."""
        source = (
            'screen s {\n'
            '  body {\n'
            '    code "print(\\"hello\\")" title="demo.py" language="python" copyable=true\n'
            '    code "readonly" language="text" copyable=false\n'
            '  }\n'
            '}\n'
        )
        doc = parse_source(source, strict=True)
        ir = evaluate_screen(doc, "s")
        json.dumps(ir.to_dict(), ensure_ascii=False)

        code_nodes = [n for n in _collect_nodes(ir.root) if n.type == "code"]
        self.assertEqual(len(code_nodes), 2)
        self.assertIs(code_nodes[0].props["copyable"], True)
        self.assertIs(code_nodes[1].props["copyable"], False)

        # Vérifie l'échappement XSS et la conformité CSP stricte
        xss_doc = parse_source(
            'screen x {\n  code "<script>alert(1)</script>" title="<b>x</b>" language="html"\n}\n',
            strict=True,
        )
        html_frag, _ = compile_screen_fragment(xss_doc, "x")
        self.assertIn('data-rui-copy-code="1"', html_frag)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_frag)
        self.assertIn("&lt;b&gt;x&lt;/b&gt;", html_frag)
        self.assertNotIn("<script>", html_frag)
        self.assertNotIn("onclick=", html_frag.lower())

        css = build_stylesheet({"preset": "linear"}, {})
        self.assertIn(".rui-code-block", css)
        self.assertIn(".rui-code-copy", css)

        js = (REPO_ROOT / "src" / "realui" / "static" / "realui.js").read_text(encoding="utf-8")
        self.assertIn("data-rui-copy-code", js)

        for gram_path in (
            REPO_ROOT / "editors" / "vscode-realui" / "syntaxes" / "realui.tmLanguage.json",
            REPO_ROOT / "src" / "realui" / "editor_extension" / "syntaxes" / "realui.tmLanguage.json",
        ):
            gram = json.loads(gram_path.read_text(encoding="utf-8"))
            ctrl = gram["repository"]["control-tags"]["patterns"][0]["match"]
            self.assertIn("code", ctrl)

    def test_demo_four_screens_code_inspector_and_invoice_creation(self) -> None:
        """
        Vérifie la nouvelle démo 4 écrans (`dashboard`, `create`, `clients`, `settings`),
        l'inspecteur « Voir le code » et la validation/ajout de facture sur `create`.
        """
        app = create_demo_app()
        self.assertIsNotNone(app._ui_file)
        assert app._ui_file is not None

        project = load_project(app._ui_file)
        self.assertEqual(project.global_errors, [])
        self.assertEqual(project.component_errors, {})
        self.assertEqual(project.screen_errors, {})
        for scr in ("dashboard", "create", "clients", "settings"):
            self.assertIn(scr, project.screens)

        fake = _FakeSession()
        for hook in app._on_connect_handlers:
            asyncio.run(hook(fake))  # type: ignore[arg-type]

        # Compile les 4 écrans sans erreur
        for scr in ("dashboard", "create", "clients", "settings"):
            html_out, _ = compile_screen_fragment(project, scr, context=fake.state)
            self.assertIn("Voir le code", html_out)

        # Ouvre l'inspecteur sur `create` et vérifie les extraits .realui et action
        open_code_fn = app._actions["demo.open_code"]
        asyncio.run(open_code_fn(fake, arg="create"))  # type: ignore[call-arg, arg-type]
        self.assertTrue(fake.state["show_code_modal"])
        self.assertEqual(fake.state["code_decl_file"], "ui/screens/create.realui")
        self.assertIn("invoice_form", fake.state["code_decl_source"])
        self.assertIn("create_invoice", fake.state["code_action_source"])

        # Soumission invalide -> erreurs inline remplies, pas d'ajout de facture
        initial_count = len(fake.state["invoices"])
        create_fn = app._actions["demo.create_invoice"]
        fake.form_data = {"client": "", "amount": "-5", "status": "pending", "notes": ""}
        asyncio.run(create_fn(fake))  # type: ignore[arg-type]
        self.assertEqual(len(fake.state["invoices"]), initial_count)
        self.assertTrue(fake.state["errors"]["client"])
        self.assertTrue(fake.state["errors"]["amount"])

        # Soumission valide -> ajoute une facture et navigue vers `dashboard`
        fake.form_data = {
            "client": "Maison Claire",
            "amount": "650",
            "status": "paid",
            "notes": "Prestation design",
            "send_email": True,
            "auto_remind": False,
        }
        asyncio.run(create_fn(fake))  # type: ignore[arg-type]
        self.assertEqual(len(fake.state["invoices"]), initial_count + 1)
        self.assertEqual(fake.state["invoices"][0]["client"], "Maison Claire")
        self.assertEqual(fake.navigations[-1], "dashboard")

    def test_cli_version_and_release_metadata_files(self) -> None:
        """Vérifie `--version` et la présence des fichiers open-source de la release v1.0.0."""
        self.assertEqual(__version__, "1.0.0")

        env = os.environ.copy()
        env["PYTHONPATH"] = str(REPO_ROOT / "src")
        proc = subprocess.run(
            [sys.executable, "-m", "realui.cli", "--version"],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("realui 1.0.0", proc.stdout)

        for rel in (
            "LICENSE",
            "CHANGELOG.md",
            "SECURITY.md",
            "README.md",
            "pyproject.toml",
            ".github/workflows/ci.yml",
        ):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), msg=f"Fichier release manquant : {rel}")
            self.assertGreater(path.stat().st_size, 0, msg=f"Fichier vide : {rel}")

        self.assertIn("Apache License", (REPO_ROOT / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("Apache-2.0", (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_editor_extension_js_and_setup_sync(self) -> None:
        """Vérifie `extension.js`, `package.json`, `setup_editor()` et la config PyPI."""
        vscode_dir = REPO_ROOT / "editors" / "vscode-realui"
        pkg_dir = REPO_ROOT / "src" / "realui" / "editor_extension"

        ext_a = (vscode_dir / "extension.js").read_text(encoding="utf-8")
        ext_b = (pkg_dir / "extension.js").read_text(encoding="utf-8")
        self.assertEqual(ext_a, ext_b)
        self.assertIn("createTextEditorDecorationType", ext_a)
        self.assertIn("showClosingLabels", ext_a)
        self.assertIn("showActionHints", ext_a)
        self.assertIn("deactivate", ext_a)

        pkg_a = (vscode_dir / "package.json").read_text(encoding="utf-8")
        pkg_b = (pkg_dir / "package.json").read_text(encoding="utf-8")
        self.assertEqual(pkg_a, pkg_b)
        manifest = json.loads(pkg_a)
        self.assertEqual(manifest.get("main"), "./extension.js")
        self.assertIn("onLanguage:realui", manifest.get("activationEvents", []))
        props = manifest.get("contributes", {}).get("configuration", {}).get("properties", {})
        self.assertIn("realui.showClosingLabels", props)
        self.assertIn("realui.showActionHints", props)

        pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"editor_extension/*"', pyproject)

        with tempfile.TemporaryDirectory() as tmp:
            installed = setup_editor("vscode", home_dir=Path(tmp))
            self.assertEqual(len(installed), 1)
            installed_dir = installed[0][1]
            self.assertTrue((installed_dir / "extension.js").is_file())
            self.assertEqual((installed_dir / "extension.js").read_text(encoding="utf-8"), ext_a)

        node_bin = shutil.which("node")
        if node_bin:
            proc = subprocess.run(
                [node_bin, "--check", str(vscode_dir / "extension.js")],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

    def test_shortcut_r_and_threadsafe_reload(self) -> None:
        """Vérifie le raccourci `r`, `reload_ui_threadsafe()`, 0 client et erreur syntaxique."""
        reloaded = []
        opened = []
        shortcuts = TerminalShortcuts(
            url="http://127.0.0.1:8000",
            on_reload_ui=lambda: reloaded.append("r"),
            on_format_ui=lambda: None,
            on_restart_server=None,
            on_open_browser=lambda: opened.append("o"),
            on_quit=lambda: None,
        )
        shortcuts._handle_key("r")
        shortcuts._handle_key("o")
        self.assertEqual(reloaded, ["r"])
        self.assertEqual(opened, ["o"])

        with tempfile.TemporaryDirectory() as tmp:
            ui_path = Path(tmp) / "app.realui"
            ui_path.write_text(
                'screen home {\n  text "Version initiale"\n}\n',
                encoding="utf-8",
            )
            sessions = SessionManager()
            sent_messages: list[dict[str, Any]] = []

            class _FakeWebSocket:
                async def send_json(self, payload: dict[str, Any]) -> None:
                    sent_messages.append(payload)

            session = Session(_FakeWebSocket(), initial_screen="home")  # type: ignore[arg-type]
            sessions.add(session)

            app = create_asgi_app(ui_path, actions={}, sessions=sessions, dev_mode=True)

            async def _run_reload_test() -> bool:
                async with app.router.lifespan_context(app):
                    ui_path.write_text(
                        'screen home {\n  text "Version rechargée R"\n}\n',
                        encoding="utf-8",
                    )
                    # Déclenche `reload_ui_threadsafe()` depuis un thread dédié comme `TerminalShortcuts`
                    result: dict[str, bool] = {"ok": False}

                    def _call_in_thread() -> None:
                        result["ok"] = app.state.reload_ui_threadsafe()

                    t = threading.Thread(target=_call_in_thread)
                    t.start()
                    while t.is_alive():
                        await asyncio.sleep(0.01)
                    t.join()
                    return result["ok"]

            ok = asyncio.run(_run_reload_test())
            self.assertTrue(ok)
            self.assertTrue(sent_messages)
            hmr_msg = sent_messages[-1]
            self.assertEqual(hmr_msg["type"], "hmr_update")
            self.assertIn("Version rechargée R", hmr_msg["html"])

            # 0 client connecté -> aucune exception
            empty_sessions = SessionManager()
            had_error = asyncio.run(push_ui_update(ui_path, empty_sessions, reason="test"))
            self.assertFalse(had_error)

            # Erreur de syntaxe -> retourne True sans lever d'exception
            ui_path.write_text('screen home {\n  text "non fermé\n', encoding="utf-8")
            had_error = asyncio.run(push_ui_update(ui_path, empty_sessions, reason="test"))
            self.assertTrue(had_error)

    def test_clean_ctrl_c_shutdown(self) -> None:
        """Vérifie qu'un Ctrl+C (`KeyboardInterrupt`) s'arrête proprement sans traceback."""
        with tempfile.TemporaryDirectory() as tmp:
            ui_path = Path(tmp) / "app.realui"
            ui_path.write_text('screen home {\n  text "OK"\n}\n', encoding="utf-8")

            # 1) CLI : intercepte KeyboardInterrupt et sort avec le code 0
            buf_cli = io.StringIO()
            with patch.object(realui_cli, "_cmd_check", side_effect=KeyboardInterrupt):
                with redirect_stdout(buf_cli):
                    with self.assertRaises(SystemExit) as cm:
                        realui_cli.main(["check", str(ui_path)])
            self.assertEqual(cm.exception.code, 0)
            self.assertIn("Serveur arrêté", buf_cli.getvalue())

            # 2) API `RealUI.run()` : intercepte KeyboardInterrupt sans remonter de traceback
            ui = RealUI()
            ui.load(ui_path)
            buf_run = io.StringIO()
            with patch("uvicorn.Server.run", side_effect=KeyboardInterrupt):
                with redirect_stdout(buf_run):
                    ui.run(host="127.0.0.1", port=8799, reload=False, open_browser=False)
            self.assertIn("Serveur arrêté", buf_run.getvalue())


if __name__ == "__main__":
    unittest.main()
