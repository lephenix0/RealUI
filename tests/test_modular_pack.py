from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from realui import RealUI, Router
from realui.compiler import compile_document, compile_screen_fragment
from realui.design import build_stylesheet
from realui.ir import UINode, evaluate_screen
from realui.project import load_project
from realui.server import create_asgi_app
from realui.session import SessionManager

# Racine du dépôt local Real UI pour localiser `examples/` et `editors/`
REPO_ROOT = Path(__file__).resolve().parent.parent


def _collect_nodes(node: UINode | None) -> list[UINode]:
    """Parcourt récursivement un arbre `UINode` et retourne la liste à plat de tous ses nœuds."""
    if node is None:
        return []
    found = [node]
    for child in node.children:
        found.extend(_collect_nodes(child))
    return found


async def _asgi_get(app: Any, path: str) -> tuple[int, dict[str, str], bytes]:
    """
    Exécute une requête HTTP GET directement contre une application ASGI Starlette
    sans ouvrir de socket réseau ni dépendre d'une bibliothèque HTTP externe.
    """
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
        "headers": [],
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
        # Attend la déconnexion comme un vrai serveur ASGI (sans boucler à vide)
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


class TestModularPack(unittest.TestCase):
    """Suite de tests de validation du pack v1 Modulaire, Preset Linear, Logo SVG et Extension."""

    def test_single_file_non_regression(self) -> None:
        """Vérifie la non-régression complète du mode fichier unique (`examples/app.realui`)."""
        app_path = REPO_ROOT / "examples" / "app.realui"
        project = load_project(app_path)

        self.assertFalse(project.is_directory)
        self.assertIn("home", project.screens)
        self.assertIn("create", project.screens)
        self.assertEqual(project.default_screen, "home")

        context = {
            "total_label": "1 tâche",
            "tasks": [
                {
                    "id": "t1",
                    "title": "Test non-régression",
                    "description": "Toujours fonctionnel",
                    "status_label": "En cours",
                    "level": "primary",
                    "toggle_label": "Terminer",
                }
            ],
        }
        screen_ir = evaluate_screen(project, "home", context=context)
        # L'IR doit rester 100 % sérialisable en JSON sans aucun HTML/CSS
        serialized = json.dumps(screen_ir.to_dict(), ensure_ascii=False)
        self.assertIn("Test non-régression", serialized)

        html_fragment, css_text = compile_screen_fragment(project, "home", context=context)
        self.assertIn("Test non-régression", html_fragment)
        self.assertIn("html[data-preset=\"material\"]", css_text)

        full_html = compile_document(project, screen_name="home", context=context)
        self.assertIn('<link rel="icon" type="image/svg+xml" href="/_realui/logo.svg" />', full_html)

    def test_modular_mode_and_linear_preset(self) -> None:
        """Vérifie le chargement du dossier `examples/modular_app/ui` et la compilation du preset `linear`."""
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        project = load_project(ui_dir)

        self.assertTrue(project.is_directory)
        self.assertEqual(project.theme.get("preset"), "linear")
        self.assertEqual(project.default_screen, "home")
        self.assertIn("navbar", project.components)
        self.assertIn("home", project.screens)
        self.assertIn("create", project.screens)
        self.assertEqual(project.global_errors, [])
        self.assertEqual(project.screen_errors, {})
        self.assertEqual(project.component_errors, {})

        # Vérifie que la police par défaut du preset `linear` est bien `inter`
        ir_default_font = evaluate_screen(project, "home")
        self.assertEqual(ir_default_font.theme["preset"], "linear")
        self.assertEqual(ir_default_font.theme["font"], "inter")

        _, css_text = compile_screen_fragment(project, "home")
        self.assertIn('html[data-preset="linear"]', css_text)
        self.assertIn(".rui-error-boundary", css_text)

        # Vérifie aussi la police par défaut `inter` quand `font` n'est pas explicité dans theme
        css_no_font = build_stylesheet({"preset": "linear"}, {})
        self.assertIn("RealUI Inter", css_no_font)

    def test_scoped_styles_without_collision(self) -> None:
        """Vérifie le scoping automatique : `s_home__box` et `s_create__box` coexistent sans collision."""
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        project = load_project(ui_dir)

        self.assertIn("panel", project.styles)
        self.assertIn("c_navbar__bar_box", project.styles)
        self.assertIn("s_home__box", project.styles)
        self.assertIn("s_create__box", project.styles)

        self.assertEqual(project.styles["s_home__box"]["padding"], "md")
        self.assertEqual(project.styles["s_create__box"]["padding"], "lg")

        # Vérifie que les classes CSS scopées distinctes sont bien générées
        _, css_text = compile_screen_fragment(project, "home")
        self.assertIn(".rui-style-s_home__box", css_text)
        self.assertIn(".rui-style-s_create__box", css_text)
        self.assertIn(".rui-style-c_navbar__bar_box", css_text)

    def test_use_component_and_props_injection(self) -> None:
        """Vérifie que `use \"navbar\" page_title=...` injecte bien ses props dans le rendu final."""
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        project = load_project(ui_dir)

        home_html, _ = compile_screen_fragment(
            project,
            "home",
            context={"tasks": [], "total_label": "0 tâche"},
        )
        self.assertIn("Real UI — Architecture Modulaire", home_html)
        self.assertIn("0 tâche", home_html)

        create_html, _ = compile_screen_fragment(
            project,
            "create",
            context={"tasks": [], "total_label": "0 tâche"},
        )
        self.assertIn("Nouvelle tâche", create_html)

    def test_error_isolation_per_screen_component_and_cycles(self) -> None:
        """
        Vérifie l'isolation stricte des erreurs :
          - un écran cassé (`broken.realui`) ne bloque pas `home.realui`,
          - `evaluate_screen(..., 'broken')` renvoie un `error_boundary` sans lever d'exception,
          - un composant cassé ou un cycle infini émet un `error_boundary` local.
        """
        with tempfile.TemporaryDirectory() as tmpdir:
            ui_root = Path(tmpdir) / "ui"
            (ui_root / "components").mkdir(parents=True)
            (ui_root / "screens").mkdir(parents=True)

            (ui_root / "theme.realui").write_text(
                'theme {\n  preset: "linear"\n}\n', encoding="utf-8"
            )
            # Écran sain
            (ui_root / "screens" / "home.realui").write_text(
                'screen home {\n  body {\n    title "Accueil sain"\n  }\n}\n',
                encoding="utf-8",
            )
            # Écran volontairement cassé (accolade non fermée / syntaxe invalide)
            (ui_root / "screens" / "broken.realui").write_text(
                'screen broken {\n  body {\n    composant_inexistant "Boom"\n  }\n}\n',
                encoding="utf-8",
            )
            # Composant volontairement cassé
            (ui_root / "components" / "bad_widget.realui").write_text(
                'component bad_widget {\n  balise_invalide "Erreur"\n}\n',
                encoding="utf-8",
            )
            # Deux composants qui s'appellent en boucle (cycle infini)
            (ui_root / "components" / "loop_a.realui").write_text(
                'component loop_a {\n  use "loop_b"\n}\n',
                encoding="utf-8",
            )
            (ui_root / "components" / "loop_b.realui").write_text(
                'component loop_b {\n  use "loop_a"\n}\n',
                encoding="utf-8",
            )
            # Écran qui invoque le composant cassé et le cycle
            (ui_root / "screens" / "diag.realui").write_text(
                'screen diag {\n  body {\n    title "Toujours visible"\n    use "bad_widget"\n    use "loop_a"\n  }\n}\n',
                encoding="utf-8",
            )

            project = load_project(ui_root)

            # L'écran `home` reste parfaitement sain malgré `broken.realui`
            self.assertIn("home", project.screens)
            self.assertIn("broken", project.screen_errors)
            home_html, _ = compile_screen_fragment(project, "home")
            self.assertIn("Accueil sain", home_html)

            # L'écran cassé produit un `error_boundary` valide sans lever d'exception
            broken_ir = evaluate_screen(project, "broken")
            broken_nodes = _collect_nodes(broken_ir.root)
            self.assertTrue(any(n.type == "error_boundary" for n in broken_nodes))
            # L'IR d'erreur doit aussi rester sérialisable en JSON
            json.dumps(broken_ir.to_dict())

            broken_html, _ = compile_screen_fragment(project, "broken")
            self.assertIn('class="rui-error-boundary"', broken_html)

            # L'écran `diag` garde son titre et isole les deux pannes de composants
            diag_ir = evaluate_screen(project, "diag")
            diag_boundaries = [n for n in _collect_nodes(diag_ir.root) if n.type == "error_boundary"]
            self.assertEqual(len(diag_boundaries), 2)
            diag_html, _ = compile_screen_fragment(project, "diag")
            self.assertIn("Toujours visible", diag_html)
            self.assertIn("Cycle de composant", diag_html)

    def test_router_prefix_and_include(self) -> None:
        """Vérifie que `Router(prefix='tasks')` enregistre `tasks.create` et `tasks.delete` via `ui.include`."""
        router = Router(prefix="tasks")

        @router.action
        async def create(_session: Any) -> None:
            return None

        @router.action(name="delete")
        async def remove_task(_session: Any) -> None:
            return None

        app_ui = RealUI()
        app_ui.include(router)

        self.assertIn("tasks.create", app_ui._actions)
        self.assertIn("tasks.delete", app_ui._actions)
        self.assertIs(app_ui._actions["tasks.create"], create)
        self.assertIs(app_ui._actions["tasks.delete"], remove_task)

    def test_logo_route_and_vscode_extension_files(self) -> None:
        """Vérifie la route HTTP `/_realui/logo.svg` ainsi que la validité des fichiers VS Code."""
        ui_dir = REPO_ROOT / "examples" / "modular_app" / "ui"
        asgi = create_asgi_app(ui_dir, actions={}, sessions=SessionManager(), dev_mode=False)

        status, headers, body = asyncio.run(_asgi_get(asgi, "/_realui/logo.svg"))
        self.assertEqual(status, 200)
        self.assertIn("image/svg+xml", headers.get("content-type", ""))
        self.assertIn("public", headers.get("cache-control", ""))
        self.assertIn(b"rui-flower-grad", body)

        # Vérifie aussi le SSR initial sur `/` en mode modulaire
        idx_status, _, idx_body = asyncio.run(_asgi_get(asgi, "/"))
        self.assertEqual(idx_status, 200)
        self.assertIn(b'/_realui/logo.svg', idx_body)
        self.assertIn(b'data-preset="linear"', idx_body)

        # Vérifie que les 3 fichiers JSON de l'extension éditeur sont valides et que l'icône SVG existe
        ext_root = REPO_ROOT / "editors" / "vscode-realui"
        for rel in (
            "package.json",
            "language-configuration.json",
            "syntaxes/realui.tmLanguage.json",
        ):
            data = json.loads((ext_root / rel).read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
        self.assertTrue((ext_root / "icons" / "realui.svg").is_file())


if __name__ == "__main__":
    unittest.main()
