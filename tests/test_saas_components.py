from __future__ import annotations

import json
import unittest
from pathlib import Path

from realui.compiler import compile_screen_fragment
from realui.demo import create_demo_app
from realui.design import build_stylesheet
from realui.formatter import format_source
from realui.ir import UINode, evaluate_screen
from realui.parser import RealUISyntaxError, parse_source
from realui.project import load_project

# Racine du dépôt local Real UI
REPO_ROOT = Path(__file__).resolve().parent.parent


def _collect_nodes(node: UINode | None) -> list[UINode]:
    """Parcourt récursivement un `UINode` et retourne la liste à plat de tous les nœuds."""
    if node is None:
        return []
    items = [node]
    for child in node.children:
        items.extend(_collect_nodes(child))
    return items


class TestSaasComponents(unittest.TestCase):
    """Suite de validation complète des 4 composants SaaS (`sidebar`, `table`, `tabs`, `modal`)."""

    def test_strict_validation_accepts_saas_dashboard_and_rejects_invalid_shapes(self) -> None:
        """
        Vérifie la validation stricte :
          - `src/realui/demo_app/ui` charge sans aucune erreur,
          - `tab` sans `id` ou sans `label`, `modal` sans `id`, `columns` avec un tag invalide,
            et les valeurs hors énumération (`width`, `size`, `align`, `variant`) sont rejetés.
        """
        project = load_project(REPO_ROOT / "src" / "realui" / "demo_app" / "ui")
        self.assertEqual(project.global_errors, [])
        self.assertEqual(project.screen_errors, {})
        self.assertEqual(project.component_errors, {})
        self.assertIn("app_sidebar", project.components)
        self.assertIn("dashboard", project.screens)
        self.assertIn("history", project.screens)
        self.assertIn("settings", project.screens)

        invalid_cases = [
            # `tab` sans `id`
            (
                'screen s {\n  body {\n    tabs {\n      tab label="Onglet" {\n        text "Ok"\n      }\n    }\n  }\n}\n',
                "id",
            ),
            # `tab` sans `label`
            (
                'screen s {\n  body {\n    tabs {\n      tab id="t1" {\n        text "Ok"\n      }\n    }\n  }\n}\n',
                "label",
            ),
            # `modal` sans `id`
            (
                'screen s {\n  modal title="Sans ID" {\n    text "Ok"\n  }\n}\n',
                "id",
            ),
            # `columns` contenant autre chose que `col`
            (
                'screen s {\n  table {\n    columns {\n      text "Interdit"\n    }\n  }\n}\n',
                "col",
            ),
            # `sidebar.width` invalide
            (
                'screen s {\n  shell {\n    sidebar width="huge" {\n      nav_item "Accueil"\n    }\n  }\n}\n',
                "width",
            ),
            # `modal.size` invalide
            (
                'screen s {\n  modal id="m1" size="xl" {\n    text "Ok"\n  }\n}\n',
                "size",
            ),
            # `col.align` invalide
            (
                'screen s {\n  table {\n    columns {\n      col "Nom" align="between"\n    }\n  }\n}\n',
                "align",
            ),
            # `tabs.variant` invalide
            (
                'screen s {\n  tabs variant="primary" {\n    tab id="t1" label="Un" {\n      text "Ok"\n    }\n  }\n}\n',
                "variant",
            ),
        ]

        for source, expected_fragment in invalid_cases:
            with self.assertRaises(RealUISyntaxError) as ctx:
                parse_source(source, strict=True)
            self.assertIn(expected_fragment, ctx.exception.message)

    def test_pure_json_ir_dynamic_booleans_and_tabs_state(self) -> None:
        """
        Vérifie la pureté JSON de l'IR, l'évaluation typée de `modal.open`
        et la sélection automatique / contrôlée des onglets dans `tabs`.
        """
        project = load_project(REPO_ROOT / "src" / "realui" / "demo_app" / "ui")

        # 1) Modale fermée + onglet par défaut (premier onglet `all`)
        ctx_closed = {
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
            "active_tab": "inexistant",
            "show_delete_modal": False,
            "show_print_modal": False,
            "show_code_modal": False,
            "pending_delete_ref": "",
            "print_invoice": {"ref": "", "client": "", "amount_label": "", "status_label": "", "variant": "primary", "notes": ""},
        }
        ir_closed = evaluate_screen(project, "dashboard", context=ctx_closed)
        serialized_closed = json.dumps(ir_closed.to_dict(), ensure_ascii=False)
        self.assertNotIn("<div", serialized_closed)

        nodes_closed = _collect_nodes(ir_closed.root)
        modals_closed = [n for n in nodes_closed if n.type == "modal"]
        self.assertTrue(all(m.props["open"] is False for m in modals_closed))

        tabs_default = next(n for n in nodes_closed if n.type == "tabs")
        self.assertEqual(tabs_default.props["active"], "all")
        tab_children_default = [c for c in tabs_default.children if c.type == "tab"]
        self.assertIs(tab_children_default[0].props["is_active"], True)
        self.assertIs(tab_children_default[1].props["is_active"], False)

        # 2) Modale de suppression ouverte + onglet `paid` sélectionné dynamiquement
        ctx_open = {
            **ctx_closed,
            "active_tab": "paid",
            "show_delete_modal": True,
            "pending_delete_ref": "FAC-202601",
        }
        ir_open = evaluate_screen(project, "dashboard", context=ctx_open)
        json.dumps(ir_open.to_dict(), ensure_ascii=False)

        nodes_open = _collect_nodes(ir_open.root)
        delete_modal = next(n for n in nodes_open if n.type == "modal" and n.id == "delete_modal")
        self.assertIs(delete_modal.props["open"], True)

        tabs_active = next(n for n in nodes_open if n.type == "tabs")
        self.assertEqual(tabs_active.props["active"], "paid")
        tab_children_active = [c for c in tabs_active.children if c.type == "tab"]
        self.assertIs(tab_children_active[0].props["is_active"], False)
        self.assertIs(tab_children_active[1].props["is_active"], True)

    def test_html_compilation_strict_csp_and_xss_escaping(self) -> None:
        """
        Vérifie le rendu HTML des 4 composants, le respect strict de la CSP
        (zéro attribut JS inline ni `<script>`) et l'échappement XSS systématique.
        """
        project = load_project(REPO_ROOT / "src" / "realui" / "demo_app" / "ui")

        # 1) Liste vide -> `table_empty` + modales fermées absentes du DOM
        base_ctx = {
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
        }
        html_empty, _ = compile_screen_fragment(
            project,
            "dashboard",
            context=base_ctx,
        )
        self.assertIn("rui-sidebar", html_empty)
        self.assertIn("rui-nav-item", html_empty)
        self.assertIn("<thead>", html_empty)
        self.assertIn("<tbody>", html_empty)
        self.assertIn("rui-table-empty", html_empty)
        self.assertIn('colspan="5"', html_empty)
        self.assertIn('role="tablist"', html_empty)
        self.assertIn('role="tabpanel"', html_empty)
        self.assertNotIn('role="dialog"', html_empty)

        # 2) Lignes présentes + modale ouverte + tentative d'injection XSS sur tous les champs
        xss_payload = '<script>alert("xss")</script><img src=x onerror=alert(1)>'
        html_full, _ = compile_screen_fragment(
            project,
            "dashboard",
            context={
                **base_ctx,
                "invoices": [
                    {
                        "id": "1",
                        "ref": xss_payload,
                        "client": xss_payload,
                        "amount_label": "100 €",
                        "status_label": "Payée",
                        "variant": "success",
                    }
                ],
                "invoices_count": xss_payload,
                "show_delete_modal": True,
                "pending_delete_ref": xss_payload,
            },
        )
        self.assertIn('role="dialog"', html_full)
        self.assertIn('aria-modal="true"', html_full)
        self.assertIn("&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;", html_full)
        self.assertNotIn("<script>", html_full)

        # Vérifie aussi l'échappement direct de `tab.label` et `modal.title`
        xss_doc = parse_source(
            'screen xss_test {\n'
            '  tabs id="t" {\n'
            '    tab id="a" label="<script>bad</script>" {\n'
            '      text "Contenu"\n'
            "    }\n"
            "  }\n"
            '  modal id="m" open=true title="<img onerror=alert(1)>" {\n'
            '    text "Corps"\n'
            "  }\n"
            "}\n",
            strict=True,
        )
        xss_html, _ = compile_screen_fragment(xss_doc, "xss_test")
        self.assertIn("&lt;script&gt;bad&lt;/script&gt;", xss_html)
        self.assertIn("&lt;img onerror=alert(1)&gt;", xss_html)
        self.assertNotIn("<script>", xss_html)
        self.assertNotIn("onclick=", xss_html.lower())
        self.assertNotIn("onchange=", xss_html.lower())
        self.assertNotIn("onkeydown=", xss_html.lower())

    def test_linear_stylesheet_and_client_js_delegation(self) -> None:
        """Vérifie les classes CSS du preset `linear` et les handlers CSP-safe dans `realui.js`."""
        css = build_stylesheet({"preset": "linear"}, {})
        for selector in (
            'html[data-preset="linear"]',
            ".rui-sidebar",
            ".rui-table",
            ".rui-tabs",
            ".rui-modal",
        ):
            self.assertIn(selector, css)

        js = (REPO_ROOT / "src" / "realui" / "static" / "realui.js").read_text(
            encoding="utf-8"
        )
        self.assertIn("data-rui-tab-trigger", js)
        self.assertIn("Escape", js)
        self.assertIn("data-rui-modal", js)
        self.assertIn("data-rui-sidebar-toggle", js)

    def test_formatter_and_vscode_grammar_include_saas_tags(self) -> None:
        """Vérifie l'idempotence de `format_source` et l'extension VS Code JSON."""
        raw = (
            'screen demo {\n'
            'shell {\n'
            'sidebar title="Menu" width="md" {\n'
            'nav_item "Accueil" icon="home" navigate="demo" active=true\n'
            '}\n'
            'body {\n'
            'tabs id="t" variant="pills" {\n'
            'tab id="a" label="Onglet A" {\n'
            'table striped=true {\n'
            'columns {\n'
            'col "Nom"\n'
            '}\n'
            'table_empty "Vide"\n'
            '}\n'
            '}\n'
            '}\n'
            '}\n'
            '}\n'
            'modal id="m" open=false title="Confirmation" {\n'
            'text "Sûr ?"\n'
            '}\n'
            '}\n'
        )
        formatted_once = format_source(raw)
        formatted_twice = format_source(formatted_once)
        self.assertEqual(formatted_once, formatted_twice)
        # Le code formaté doit passer la validation stricte sans erreur
        doc = parse_source(formatted_once, strict=True)
        self.assertIn("demo", doc.screens)

        grammar_path = (
            REPO_ROOT / "editors" / "vscode-realui" / "syntaxes" / "realui.tmLanguage.json"
        )
        grammar = json.loads(grammar_path.read_text(encoding="utf-8"))
        struct_match = grammar["repository"]["structure-tags"]["patterns"][0]["match"]
        ctrl_match = grammar["repository"]["control-tags"]["patterns"][0]["match"]
        for tag in ("shell", "sidebar", "table", "columns", "table_row", "tabs", "tab", "modal"):
            self.assertIn(tag, struct_match)
        for tag in ("nav_item", "col", "cell", "table_empty"):
            self.assertIn(tag, ctrl_match)

    def test_saas_dashboard_example_imports_cleanly(self) -> None:
        """Vérifie que `create_demo_app()` embarque proprement l'application SaaS et ses actions."""
        app = create_demo_app()
        actions = app._actions
        for expected in (
            "demo.filter_status",
            "demo.send_invoice",
            "demo.open_print",
            "demo.confirm_print",
            "demo.ask_delete",
            "demo.close_modal",
            "demo.confirm_delete",
            "demo.save_settings",
            "toggle_theme",
        ):
            self.assertIn(expected, actions)


if __name__ == "__main__":
    unittest.main()
