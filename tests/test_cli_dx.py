from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

from realui.compiler import compile_screen_fragment
from realui.demo import create_demo_app
from realui.ir import evaluate_screen
from realui.preview import create_preview_app
from realui.project import load_project
from realui.scaffolding import EXTENSION_DIR_NAME, init_project, setup_editor

# Racine du dépôt local Real UI
REPO_ROOT = Path(__file__).resolve().parent.parent


async def _asgi_get(app: Any, path: str) -> tuple[int, dict[str, str], bytes]:
    """Exécute une requête HTTP GET directement contre une application ASGI Starlette."""
    status_code = 500
    headers: dict[str, str] = {}
    body_chunks: list[bytes] = []

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8000")],
        "client": ("127.0.0.1", 0),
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
                headers[k.decode("latin1").lower()] = v.decode("latin1")
        elif message["type"] == "http.response.body":
            body_chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return status_code, headers, b"".join(body_chunks)


def _run_cli(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Exécute la CLI Real UI (`python -m realui.cli ...`) dans un sous-processus isolé."""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-m", "realui.cli", *args],
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class TestCliDeveloperExperience(unittest.TestCase):
    """Tests unitaires et CLI pour `init`, `preview`, `demo`, `setup-editor` et `check`."""

    def test_init_creates_frontend_only_and_enforces_safety(self) -> None:
        """
        Vérifie `realui init` :
          - crée exactement `theme.realui`, `components/sidebar.realui`, `screens/home.realui`, `assets/logo.svg`,
          - zéro fichier `.py` généré dans toute l'arborescence,
          - passe `load_project()` et `evaluate_screen()` sans erreur,
          - refuse `realui init realui` (conflit `import realui`),
          - refuse d'écraser un dossier non vide sans `--force` et réussit avec `--force`,
          - respecte `--preset material` et `--preset real`.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            ui_dir = root / "ui"

            proc = _run_cli("init", str(ui_dir), cwd=root)
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)
            self.assertIn("realui preview", proc.stdout)

            expected_files = {
                ui_dir / "theme.realui",
                ui_dir / "components" / "sidebar.realui",
                ui_dir / "screens" / "home.realui",
                ui_dir / "assets" / "logo.svg",
            }
            actual_files = {p for p in ui_dir.rglob("*") if p.is_file()}
            self.assertEqual(actual_files, expected_files)
            self.assertEqual(list(ui_dir.rglob("*.py")), [])

            project = load_project(ui_dir)
            self.assertEqual(project.global_errors, [])
            self.assertEqual(project.component_errors, {})
            self.assertEqual(project.screen_errors, {})
            self.assertEqual(project.theme.get("preset"), "linear")
            ir = evaluate_screen(project, "home")
            json.dumps(ir.to_dict(), ensure_ascii=False)

            # Refus strict du nom `realui`
            bad_proc = _run_cli("init", "realui", cwd=root)
            self.assertNotEqual(bad_proc.returncode, 0)
            self.assertIn("import realui", bad_proc.stderr)

            # Refus d'écraser un dossier non vide sans `--force`
            with self.assertRaises(FileExistsError):
                init_project(ui_dir, preset="material", force=False)

            # Succès avec `--force` + respect des presets `material` et `real`
            init_project(ui_dir, preset="material", force=True)
            mat_project = load_project(ui_dir)
            self.assertEqual(mat_project.theme.get("preset"), "material")
            self.assertEqual(mat_project.theme.get("font"), "roboto")

            real_dir = root / "ui_real"
            init_project(real_dir, preset="real")
            real_project = load_project(real_dir)
            self.assertEqual(real_project.theme.get("preset"), "real")
            self.assertEqual(real_project.theme.get("font"), "system")

    def test_preview_app_serves_init_project_without_backend(self) -> None:
        """
        Vérifie `create_preview_app` sur un dossier généré par `realui init` :
        SSR HTTP 200 valide, logo accessible via `/assets/logo.svg` et fallback toast propre.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            ui_dir = Path(tmpdir) / "ui"
            init_project(ui_dir, preset="linear")

            app = create_preview_app(ui_dir)
            asgi = app.asgi_app

            status, _, body = asyncio.run(_asgi_get(asgi, "/"))
            self.assertEqual(status, 200)
            html = body.decode("utf-8")
            self.assertIn("Bienvenue sur Real UI", html)
            self.assertIn('data-preset="linear"', html)

            # L'asset `ui/assets/logo.svg` créé par `init` doit aussi être servi proprement
            asset_status, asset_headers, asset_body = asyncio.run(
                _asgi_get(asgi, "/assets/logo.svg")
            )
            self.assertEqual(asset_status, 200)
            self.assertIn("image/svg+xml", asset_headers.get("content-type", ""))
            self.assertIn(b"rui-flower-grad", asset_body)

            # Vérifie la notification du fallback_action pour toute action non branchée
            sent_messages: list[dict[str, Any]] = []

            class _FakeSession:
                async def notify(self, message: str, tone: str = "info") -> None:
                    sent_messages.append({"message": message, "tone": tone})

            assert app._fallback_action is not None
            asyncio.run(app._fallback_action(_FakeSession(), "create_invoice"))
            self.assertEqual(len(sent_messages), 1)
            self.assertIn("create_invoice", sent_messages[0]["message"])
            self.assertEqual(sent_messages[0]["tone"], "info")

    def test_demo_app_loads_screens_and_writes_nothing_to_cwd(self) -> None:
        """
        Vérifie `create_demo_app()` :
          - charge `dashboard` et `settings` sans erreur,
          - applique `--preset material` en mémoire sans toucher aux fichiers embarqués,
          - ne crée aucun fichier dans le répertoire de travail courant.
        """
        with tempfile.TemporaryDirectory() as empty_cwd:
            prev_cwd = Path.cwd()
            try:
                os.chdir(empty_cwd)
                app = create_demo_app(preset="material")
                self.assertIsNotNone(app._ui_file)
                assert app._ui_file is not None

                project = load_project(app._ui_file)
                self.assertEqual(project.global_errors, [])
                self.assertEqual(project.component_errors, {})
                self.assertEqual(project.screen_errors, {})
                self.assertIn("dashboard", project.screens)
                self.assertIn("history", project.screens)
                self.assertIn("settings", project.screens)

                # Vérifie la compilation des écrans de la démo
                dash_html, _ = compile_screen_fragment(
                    project,
                    "dashboard",
                    context={
                        "invoices": [],
                        "paid_invoices": [],
                        "pending_invoices": [],
                        "invoices_count": "0",
                        "clients_count": "0",
                        "history_count": "0",
                        "kpi_total_amount": "0 €",
                        "kpi_paid_count": "0",
                        "kpi_pending_count": "0",
                        "pref_compact_tables": False,
                        "active_tab": "all",
                        "show_delete_modal": False,
                        "show_print_modal": False,
                        "show_code_modal": False,
                        "pending_delete_ref": "",
                        "print_invoice": {"ref": "", "client": "", "amount_label": "", "status_label": "", "variant": "primary", "notes": ""},
                    },
                )
                self.assertIn("Commandes &amp; Facturation", dash_html)

                settings_html, _ = compile_screen_fragment(
                    project,
                    "settings",
                    context={
                        "invoices_count": "0",
                        "clients_count": "0",
                        "history_count": "0",
                        "active_preset": "material",
                        "pref_compact_tables": False,
                        "pref_reduce_motion": False,
                        "pref_high_contrast": False,
                        "pref_notifications": True,
                        "pref_auto_ref": True,
                        "workspace_name": "Real UI Démo",
                        "workspace_currency": "EUR",
                        "show_code_modal": False,
                    },
                )
                self.assertIn("Paramètres &amp; Apparence", settings_html)

                # Vérifie la surcharge de thème en mémoire via l'application ASGI
                status, _, body = asyncio.run(_asgi_get(app.asgi_app, "/"))
                self.assertEqual(status, 200)
                self.assertIn(b'data-preset="material"', body)

                # Aucun fichier ne doit avoir été créé dans le dossier de travail courant
                self.assertEqual(list(Path(empty_cwd).iterdir()), [])
            finally:
                os.chdir(prev_cwd)

    def test_setup_editor_installs_extension_into_fake_home(self) -> None:
        """
        Vérifie `setup_editor` dans un `$HOME` temporaire contenant `.vscode` et `.antigravity`,
        ainsi que le comportement silencieux sans crash lorsqu'aucun dossier éditeur n'existe.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            fake_home = Path(tmpdir)
            # 1) Aucun dossier éditeur présent -> retourne [] sans exception
            self.assertEqual(setup_editor("auto", home_dir=fake_home), [])

            # 2) Présence de `.vscode` et `.antigravity` -> copie complète dans les deux
            (fake_home / ".vscode").mkdir()
            (fake_home / ".antigravity").mkdir()

            installed = setup_editor("auto", home_dir=fake_home)
            self.assertEqual(len(installed), 2)

            for editor_folder in (".vscode", ".antigravity"):
                ext_dir = fake_home / editor_folder / "extensions" / EXTENSION_DIR_NAME
                for rel in (
                    "package.json",
                    "language-configuration.json",
                    "syntaxes/realui.tmLanguage.json",
                    "icons/realui.svg",
                ):
                    self.assertTrue(
                        (ext_dir / rel).is_file(),
                        msg=f"Fichier manquant dans {editor_folder}: {rel}",
                    )

    def test_cli_help_and_check_subcommands(self) -> None:
        """Vérifie que `--help` liste toutes les commandes et que `check` valide `ui/`."""
        help_proc = _run_cli("--help")
        self.assertEqual(help_proc.returncode, 0, msg=help_proc.stderr)
        for cmd in ("init", "preview", "demo", "setup-editor", "run", "fmt", "check"):
            self.assertIn(cmd, help_proc.stdout)

        with tempfile.TemporaryDirectory() as tmpdir:
            ui_dir = Path(tmpdir) / "ui"
            init_project(ui_dir)
            check_proc = _run_cli("check", str(ui_dir))
            self.assertEqual(check_proc.returncode, 0, msg=check_proc.stderr)
            self.assertIn("Validation réussie", check_proc.stdout)


if __name__ == "__main__":
    unittest.main()
