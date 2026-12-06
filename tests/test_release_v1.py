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
from realui.design import VALID_ICONS, build_stylesheet
from realui.ir import UINode, evaluate_screen
from realui.logger import format_shortcuts_help, format_shortcuts_hint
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

    async def set_theme(self, mode: str) -> None:
        self.state["theme_mode"] = mode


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
        Vérifie la nouvelle démo 5 écrans (`dashboard`, `create`, `clients`, `history`, `settings`),
        l'inspecteur « Voir le code », l'envoi, l'aperçu avant impression, l'historique et la création.
        """
        app = create_demo_app()
        self.assertIsNotNone(app._ui_file)
        assert app._ui_file is not None

        project = load_project(app._ui_file)
        self.assertEqual(project.global_errors, [])
        self.assertEqual(project.component_errors, {})
        self.assertEqual(project.screen_errors, {})
        for scr in ("dashboard", "create", "clients", "history", "settings"):
            self.assertIn(scr, project.screens)

        fake = _FakeSession()
        for hook in app._on_connect_handlers:
            asyncio.run(hook(fake))  # type: ignore[arg-type]

        # Compile les 5 écrans sans erreur et vérifie le sidebar pliable + avatar en-tête
        for scr in ("dashboard", "create", "clients", "history", "settings"):
            html_out, _ = compile_screen_fragment(project, scr, context=fake.state)
            self.assertIn("Voir le code", html_out)
            self.assertIn('data-rui-toggle-sidebar="1"', html_out)
            self.assertIn("rui-sidebar-footer", html_out)
            self.assertIn("rui-collapsed-only", html_out)
            self.assertIn("Mode sombre", html_out)
            self.assertIn("Déconnexion", html_out)
            self.assertIn("rui-nav-switch", html_out)

        # Bascule Mode sombre met à jour is_dark_mode
        asyncio.run(app._actions["toggle_theme"](fake, arg="dark"))  # type: ignore[call-arg, arg-type]
        self.assertTrue(fake.state["is_dark_mode"])
        dash_dark, _ = compile_screen_fragment(project, "dashboard", context=fake.state)
        self.assertIn("rui-kpi-grid", dash_dark)
        self.assertIn("rui-nav-item-toggle is-checked", dash_dark)

        # Ouvre l'inspecteur sur `history` puis `create`
        open_code_fn = app._actions["demo.open_code"]
        asyncio.run(open_code_fn(fake, arg="history"))  # type: ignore[call-arg, arg-type]
        self.assertEqual(fake.state["code_decl_file"], "ui/screens/history.realui")
        asyncio.run(open_code_fn(fake, arg="create"))  # type: ignore[call-arg, arg-type]
        self.assertTrue(fake.state["show_code_modal"])
        self.assertEqual(fake.state["code_decl_file"], "ui/screens/create.realui")
        self.assertIn("invoice_form", fake.state["code_decl_source"])
        self.assertIn("create_invoice", fake.state["code_action_source"])

        # Envoi + Aperçu avant impression alimentent bien l'historique
        history_before = len(fake.state["history"])
        asyncio.run(app._actions["demo.send_invoice"](fake, arg="inv_1"))  # type: ignore[call-arg, arg-type]
        self.assertEqual(len(fake.state["history"]), history_before + 1)
        self.assertEqual(fake.state["history"][0]["type_label"], "Envoi")

        asyncio.run(app._actions["demo.open_print"](fake, arg="inv_2"))  # type: ignore[call-arg, arg-type]
        self.assertTrue(fake.state["show_print_modal"])
        self.assertEqual(fake.state["print_invoice"]["ref"], "FAC-202602")

        asyncio.run(app._actions["demo.confirm_print"](fake))  # type: ignore[arg-type]
        self.assertFalse(fake.state["show_print_modal"])
        self.assertEqual(len(fake.state["history"]), history_before + 2)
        self.assertEqual(fake.state["history"][0]["type_label"], "Impression")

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
        """Vérifie `--version`, PEP 639, `CONTRIBUTING.md` et la suppression de `examples/saas_dashboard/`."""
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
            "CONTRIBUTING.md",
            "ROADMAP.md",
            "SECURITY.md",
            "README.md",
            "pyproject.toml",
            ".github/workflows/ci.yml",
        ):
            path = REPO_ROOT / rel
            self.assertTrue(path.is_file(), msg=f"Fichier release manquant : {rel}")
            self.assertGreater(path.stat().st_size, 0, msg=f"Fichier vide : {rel}")

        self.assertIn("Apache License", (REPO_ROOT / "LICENSE").read_text(encoding="utf-8"))
        roadmap_txt = (REPO_ROOT / "ROADMAP.md").read_text(encoding="utf-8")
        self.assertIn("v1.0.0", roadmap_txt)
        self.assertIn("v1.0.1", roadmap_txt)
        self.assertIn("v1.1.0", roadmap_txt)
        self.assertNotIn("v2.0", roadmap_txt)
        readme_txt = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("ROADMAP.md", readme_txt)

        pyproject_txt = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('license = "Apache-2.0"', pyproject_txt)
        self.assertIn('license-files = ["LICENSE"]', pyproject_txt)
        self.assertNotIn("License :: OSI Approved", pyproject_txt)
        self.assertFalse((REPO_ROOT / "examples" / "saas_dashboard").exists())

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
        self.assertIn("realui.hintMode", props)
        self.assertIn("realui.hintLanguage", props)
        commands = manifest.get("contributes", {}).get("commands", [])
        self.assertTrue(any(c.get("command") == "realui.toggleHintMode" for c in commands))
        self.assertIn("onCommand:realui.toggleHintMode", manifest.get("activationEvents", []))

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

    def test_collapsible_sidebar_avatar_and_tabs_scrollbar_fix(self) -> None:
        """
        Vérifie `sidebar collapsible=true`, `sidebar_footer`, `avatar`,
        le bouton CSP-safe `data-rui-toggle-sidebar`, le CSS anti-scrollbar des tabs
        et la persistance `realui:sidebar-collapsed` dans `realui.js`.
        """
        source = (
            'screen admin {\n'
            '  shell {\n'
            '    sidebar title="Admin" collapsible=true {\n'
            '      nav_item "Accueil" icon="home" navigate="admin" active=true\n'
            '      sidebar_footer {\n'
            '        avatar "CL" name="Camille Laurent" role="Admin" size="sm"\n'
            '      }\n'
            '    }\n'
            '    column {\n'
            '      header align="between" {\n'
            '        title "Tableau"\n'
            '        avatar "CL" name="Camille Laurent" size="sm" navigate="admin" apply="collapsed-only"\n'
            '      }\n'
            '      body {\n'
            '        tabs id="t" {\n'
            '          tab id="a" label="Onglet A" {\n'
            '            button "Action" action="go" variant="ghost" size="sm"\n'
            '          }\n'
            '        }\n'
            '      }\n'
            '    }\n'
            '  }\n'
            '}\n'
        )
        doc = parse_source(source, strict=True)
        ir = evaluate_screen(doc, "admin")
        serialized = json.dumps(ir.to_dict(), ensure_ascii=False)
        self.assertNotIn("<aside", serialized)

        sb = next(n for n in _collect_nodes(ir.root) if n.type == "sidebar")
        self.assertIs(sb.props["collapsible"], True)

        html_out, css_out = compile_screen_fragment(doc, "admin")
        self.assertIn('data-collapsible="true"', html_out)
        self.assertIn('data-rui-toggle-sidebar="1"', html_out)
        self.assertIn("rui-sidebar-footer", html_out)
        self.assertIn("rui-collapsed-only", html_out)
        self.assertIn("rui-avatar-circle", html_out)
        self.assertIn("rui-btn-ghost", html_out)
        self.assertIn("rui-size-sm", html_out)
        self.assertNotIn("onclick=", html_out.lower())

        self.assertIn("overflow-y: hidden;", css_out)
        self.assertIn("scrollbar-width: none;", css_out)
        self.assertIn(".rui-tablist::-webkit-scrollbar", css_out)
        self.assertIn(".rui-shell.is-sidebar-collapsed", css_out)
        self.assertIn(".rui-shell:not(.is-sidebar-collapsed) .rui-collapsed-only", css_out)
        self.assertIn("height: 100vh;", css_out)
        self.assertIn("overflow: hidden;", css_out)
        self.assertIn("overflow-y: auto;", css_out)
        self.assertIn("repeat(3, minmax(0, 1fr))", css_out)

        for icon_name in ("sun", "moon", "logout", "log-out"):
            self.assertIn(icon_name, VALID_ICONS)

        js = (REPO_ROOT / "src" / "realui" / "static" / "realui.js").read_text(encoding="utf-8")
        self.assertIn("realui:sidebar-collapsed", js)
        self.assertIn('data-rui-toggle-sidebar="1"', js)
        self.assertIn("syncThemeToggles", js)

    def test_shortcuts_banner_displayed_for_demo_and_active_modes(self) -> None:
        """
        Vérifie que la légende des raccourcis n'affiche que les touches actives
        et apparaît après l'URL au démarrage de `realui demo`.
        """
        import re

        ansi_re = re.compile(r"\033\[[0-9;]*m")

        # 1) Mode demo : r, o, c, h, q (sans restart ni formater)
        demo_hint = ansi_re.sub(
            "", format_shortcuts_hint(can_reload=True, can_restart=False, can_format=False)
        )
        self.assertIn("r reload", demo_hint)
        self.assertIn("o ouvrir", demo_hint)
        self.assertIn("h aide", demo_hint)
        self.assertIn("q quitter", demo_hint)
        self.assertNotIn("restart", demo_hint)
        self.assertNotIn("formater", demo_hint)

        # 2) Mode run (worker + formatage) : inclut restart et formater
        run_help = ansi_re.sub(
            "", format_shortcuts_help(can_reload=True, can_restart=True, can_format=True)
        )
        self.assertIn("r  →", run_help)
        self.assertIn("R  →", run_help)
        self.assertIn("f  →", run_help)

        # 3) Démarrage de `create_demo_app().run(..., reload=False)` -> URL puis bannière raccourcis
        app = create_demo_app()
        buf = io.StringIO()
        with patch("uvicorn.Server.run", return_value=None):
            with redirect_stdout(buf):
                app.run(host="127.0.0.1", port=8798, reload=False, open_browser=False)

        plain_out = ansi_re.sub("", buf.getvalue())
        url_pos = plain_out.find("http://127.0.0.1:8798")
        hint_pos = plain_out.find("Raccourcis :")
        self.assertNotEqual(url_pos, -1)
        self.assertNotEqual(hint_pos, -1)
        self.assertGreater(hint_pos, url_pos)
        self.assertIn("r reload", plain_out)
        self.assertIn("o ouvrir", plain_out)
        self.assertIn("q quitter", plain_out)
        self.assertNotIn("restart", plain_out)
        self.assertNotIn("formater", plain_out)


if __name__ == "__main__":
    unittest.main()
