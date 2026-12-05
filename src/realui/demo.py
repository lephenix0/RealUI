from __future__ import annotations

import importlib.resources as pkg_resources
from pathlib import Path
from typing import Any

from realui.api import RealUI
from realui.design import VALID_PRESETS
from realui.router import Router
from realui.session import Session

# Extraits courts affichés dans l'onglet « Réaction / Action » de l'inspecteur
_ACTION_SNIPPETS: dict[str, tuple[str, str, str]] = {
    "dashboard": (
        "Tableau de bord des factures",
        "actions/invoices.py — ask_delete & confirm_delete",
        '@router.action\n'
        'async def confirm_delete(session: Session) -> None:\n'
        '    target_id = session.state.get("pending_delete_id", "")\n'
        '    session.state["invoices"] = [\n'
        '        inv for inv in session.state["invoices"] if inv["id"] != target_id\n'
        '    ]\n'
        '    session.state["show_delete_modal"] = False\n'
        '    await session.render()\n'
        '    await session.notify("Facture supprimée.", tone="info")',
    ),
    "create": (
        "Formulaire de création",
        "actions/invoices.py — create_invoice",
        '@router.action\n'
        'async def create_invoice(session: Session) -> None:\n'
        '    client = str(await session.get_value("client")).strip()\n'
        '    amount = float(await session.get_value("amount"))\n'
        '    send_email = session.get_bool("send_email")\n'
        '    if not client or amount <= 0:\n'
        '        session.state["errors"] = {"client": "Champ requis"}\n'
        '        await session.render()\n'
        '        return\n'
        '    await session.navigate("dashboard")',
    ),
    "clients": (
        "Répertoire clients",
        "actions/clients.py — search_clients & add_client",
        '@router.action\n'
        'async def search_clients(session: Session) -> None:\n'
        '    query = str(await session.get_value("client_query")).strip().lower()\n'
        '    session.state["filtered_clients"] = [\n'
        '        c for c in session.state["clients"]\n'
        '        if query in c["name"].lower() or query in c["email"].lower()\n'
        '    ]\n'
        '    await session.render()',
    ),
    "settings": (
        "Paramètres & Apparence",
        "actions/settings.py — set_preset & toggle_pref",
        '@router.action\n'
        'async def set_preset(session: Session, arg: str = "") -> None:\n'
        '    app.set_theme_overrides(preset=arg)\n'
        '    session.state["active_preset"] = arg\n'
        '    await session.render()\n'
        '    await session.notify(f"Preset appliqué : {arg}", tone="info")',
    ),
}


def _recompute_invoice_metrics(session: Session) -> None:
    """Met à jour les compteurs et listes filtrées dérivés des factures de la session."""
    invoices: list[dict[str, Any]] = session.state.get("invoices", [])
    paid = [inv for inv in invoices if inv.get("status") == "paid"]
    pending = [inv for inv in invoices if inv.get("status") != "paid"]
    total = sum(float(inv.get("amount", 0.0)) for inv in invoices)

    session.state["invoices_count"] = str(len(invoices))
    session.state["paid_invoices"] = paid
    session.state["pending_invoices"] = pending
    session.state["kpi_paid_count"] = str(len(paid))
    session.state["kpi_pending_count"] = str(len(pending))
    session.state["kpi_total_amount"] = f"{total:,.0f} €".replace(",", " ")


def _filter_clients_list(session: Session) -> None:
    """Filtre le répertoire clients selon `client_query`."""
    query = str(session.state.get("client_query", "")).strip().lower()
    clients: list[dict[str, str]] = session.state.get("clients", [])
    if not query:
        session.state["filtered_clients"] = list(clients)
    else:
        session.state["filtered_clients"] = [
            cl
            for cl in clients
            if query in cl["name"].lower() or query in cl["email"].lower()
        ]


def create_demo_app(*, preset: str | None = None) -> RealUI:
    """
    Construit la vitrine interactive de facturation en 4 écrans directement depuis
    les ressources embarquées (`src/realui/demo_app/ui`), sans écrire sur le disque.
    """
    if preset is not None and preset not in VALID_PRESETS:
        choices = ", ".join(sorted(VALID_PRESETS))
        raise ValueError(f"Preset inconnu : {preset!r} (valeurs autorisées : {choices}).")

    demo_ui_ref = pkg_resources.files("realui").joinpath("demo_app", "ui")
    demo_ui_dir = Path(str(demo_ui_ref)).resolve()

    app = RealUI()
    app.load(demo_ui_dir, title="Real UI — Démo Facturation")
    if preset is not None:
        app.set_theme_overrides(preset=preset)

    initial_preset = preset or "linear"
    demo_router = Router(prefix="demo")

    def _populate_code_inspector(session: Session, screen_key: str) -> None:
        """Charge le fichier `.realui` embarqué et l'extrait d'action pour l'écran donné."""
        key = screen_key if screen_key in _ACTION_SNIPPETS else "dashboard"
        title_label, action_title, action_src = _ACTION_SNIPPETS[key]
        decl_path = demo_ui_dir / "screens" / f"{key}.realui"
        decl_source = (
            decl_path.read_text(encoding="utf-8").strip()
            if decl_path.is_file()
            else f"// Écran {key}.realui"
        )
        session.state["code_screen_title"] = title_label
        session.state["code_decl_file"] = f"ui/screens/{key}.realui"
        session.state["code_decl_source"] = decl_source
        session.state["code_action_title"] = action_title
        session.state["code_action_source"] = action_src

    @demo_router.action
    async def open_code(session: Session, arg: str = "") -> None:
        """Ouvre la modale d'inspection du code pour l'écran courant."""
        target = arg or session.current_screen or "dashboard"
        _populate_code_inspector(session, target)
        session.state["show_code_modal"] = True
        await session.render()

    @demo_router.action
    async def close_code(session: Session) -> None:
        """Ferme la modale d'inspection du code."""
        session.state["show_code_modal"] = False
        await session.render()

    @demo_router.action
    async def filter_status(session: Session, arg: str = "") -> None:
        """Mémorise l'onglet de filtrage sélectionné sur le tableau de bord."""
        if arg in ("all", "paid", "pending"):
            session.state["active_tab"] = arg

    @demo_router.action
    async def create_invoice(session: Session) -> None:
        """Valide le formulaire `invoice_form`, affiche les erreurs inline ou ajoute la facture."""
        client = str(await session.get_value("client")).strip()
        raw_amount = str(await session.get_value("amount")).strip()
        status = str(await session.get_value("status")).strip() or "pending"
        notes = str(await session.get_value("notes")).strip()
        send_email = session.get_bool("send_email")
        auto_remind = session.get_bool("auto_remind")

        errors: dict[str, str] = {"client": "", "amount": "", "status": ""}
        amount_val = 0.0
        if not client:
            errors["client"] = "Veuillez saisir le nom du client."

        try:
            amount_val = float(raw_amount.replace(",", "."))
            if amount_val <= 0:
                errors["amount"] = "Le montant doit être supérieur à 0."
        except ValueError:
            errors["amount"] = "Veuillez saisir un montant numérique valide."

        session.state["form"] = {
            "client": client,
            "amount": raw_amount,
            "status": status,
            "notes": notes,
            "send_email": send_email,
            "auto_remind": auto_remind,
        }

        if errors["client"] or errors["amount"]:
            session.state["errors"] = errors
            await session.render()
            return

        invoices: list[dict[str, Any]] = session.state.setdefault("invoices", [])
        seq = int(session.state.get("next_invoice_seq", len(invoices) + 1))
        session.state["next_invoice_seq"] = seq + 1

        is_paid = status == "paid"
        invoices.insert(
            0,
            {
                "id": f"inv_{seq}",
                "ref": f"FAC-{202600 + seq}",
                "client": client,
                "amount": amount_val,
                "amount_label": f"{amount_val:,.0f} €".replace(",", " "),
                "status": "paid" if is_paid else "pending",
                "status_label": "Payée" if is_paid else "En attente",
                "variant": "success" if is_paid else "primary",
                "notes": notes,
            },
        )
        _recompute_invoice_metrics(session)
        session.state["form"] = {
            "client": "",
            "amount": "",
            "status": "pending",
            "notes": "",
            "send_email": True,
            "auto_remind": False,
        }
        session.state["errors"] = {"client": "", "amount": "", "status": ""}
        await session.navigate("dashboard")
        await session.notify("Facture créée avec succès.", tone="success")

    @demo_router.action
    async def ask_delete(session: Session, arg: str = "") -> None:
        """Ouvre la modale de confirmation de suppression pour une facture."""
        invoices: list[dict[str, Any]] = session.state.get("invoices", [])
        target = next((inv for inv in invoices if inv["id"] == arg), None)
        if target is None:
            return
        session.state["pending_delete_id"] = arg
        session.state["pending_delete_ref"] = target["ref"]
        session.state["show_delete_modal"] = True
        await session.render()

    @demo_router.action
    async def close_modal(session: Session) -> None:
        """Ferme la modale de suppression sans altérer les données."""
        session.state["show_delete_modal"] = False
        session.state["pending_delete_id"] = ""
        session.state["pending_delete_ref"] = ""
        await session.render()

    @demo_router.action
    async def confirm_delete(session: Session) -> None:
        """Supprime la facture confirmée et met à jour les totaux."""
        target_id = str(session.state.get("pending_delete_id", ""))
        invoices: list[dict[str, Any]] = session.state.get("invoices", [])
        session.state["invoices"] = [inv for inv in invoices if inv["id"] != target_id]
        session.state["show_delete_modal"] = False
        session.state["pending_delete_id"] = ""
        session.state["pending_delete_ref"] = ""
        _recompute_invoice_metrics(session)
        await session.render()
        await session.notify("Facture supprimée.", tone="info")

    @demo_router.action
    async def search_clients(session: Session) -> None:
        """Filtre la liste des clients depuis le champ de recherche."""
        query = str(await session.get_value("client_query")).strip()
        session.state["client_query"] = query
        _filter_clients_list(session)
        await session.render()

    @demo_router.action
    async def add_client(session: Session) -> None:
        """Ajoute un nouveau client dans le répertoire de la session."""
        name = str(await session.get_value("new_client_name")).strip()
        email = str(await session.get_value("new_client_email")).strip()
        client_errors = {"name": "", "email": ""}
        if not name:
            client_errors["name"] = "Le nom du client est requis."
        if not email or "@" not in email:
            client_errors["email"] = "Veuillez saisir une adresse email valide."

        session.state["client_form"] = {"name": name, "email": email}
        if client_errors["name"] or client_errors["email"]:
            session.state["client_errors"] = client_errors
            await session.render()
            return

        clients: list[dict[str, str]] = session.state.setdefault("clients", [])
        clients.insert(0, {"name": name, "email": email, "city": "Lyon"})
        session.state["clients_count"] = str(len(clients))
        session.state["client_form"] = {"name": "", "email": ""}
        session.state["client_errors"] = {"name": "", "email": ""}
        _filter_clients_list(session)
        await session.render()
        await session.notify("Client ajouté au répertoire.", tone="success")

    @demo_router.action
    async def set_preset(session: Session, arg: str = "") -> None:
        """Bascule le preset visuel en direct (`linear`, `real`, `material`)."""
        if arg not in VALID_PRESETS:
            return
        app.set_theme_overrides(preset=arg)
        session.state["active_preset"] = arg
        await session.render()
        await session.notify(f"Preset visuel appliqué : {arg}", tone="info")

    @demo_router.action
    async def toggle_pref(session: Session) -> None:
        """Enregistre le basculement d'un interrupteur de préférence et notifie l'utilisateur."""
        session.state["pref_notifications"] = session.get_bool("pref_notifications", True)
        session.state["pref_auto_ref"] = session.get_bool("pref_auto_ref", True)
        await session.notify("Préférence mise à jour.", tone="success")

    @demo_router.action
    async def save_settings(session: Session) -> None:
        """Enregistre les paramètres généraux de l'espace de travail."""
        name = str(await session.get_value("workspace_name")).strip()
        currency = str(await session.get_value("workspace_currency")).strip() or "EUR"
        if not name:
            await session.notify("Le nom de l'espace ne peut pas être vide.", tone="error")
            return
        session.state["workspace_name"] = name
        session.state["workspace_currency"] = currency
        await session.notify("Paramètres enregistrés.", tone="success")

    app.include(demo_router)

    @app.on_connect
    async def init_demo_session(session: Session) -> None:
        """Initialise les factures, clients, formulaire et inspecteur pour chaque onglet."""
        default_invoices = [
            {
                "id": "inv_1",
                "ref": "FAC-202601",
                "client": "Atelier Nord",
                "amount": 420.0,
                "amount_label": "420 €",
                "status": "paid",
                "status_label": "Payée",
                "variant": "success",
            },
            {
                "id": "inv_2",
                "ref": "FAC-202602",
                "client": "Studio Horizon",
                "amount": 890.0,
                "amount_label": "890 €",
                "status": "pending",
                "status_label": "En attente",
                "variant": "primary",
            },
        ]
        default_clients = [
            {"name": "Atelier Nord", "email": "compta@atelier-nord.fr", "city": "Paris"},
            {"name": "Studio Horizon", "email": "factures@horizon.io", "city": "Nantes"},
        ]

        session.state.setdefault("invoices", default_invoices)
        session.state.setdefault("next_invoice_seq", 3)
        _recompute_invoice_metrics(session)

        clients = session.state.setdefault("clients", default_clients)
        session.state.setdefault("clients_count", str(len(clients)))
        session.state.setdefault("client_query", "")
        _filter_clients_list(session)
        session.state.setdefault("client_form", {"name": "", "email": ""})
        session.state.setdefault("client_errors", {"name": "", "email": ""})

        session.state.setdefault("active_tab", "all")
        session.state.setdefault("show_delete_modal", False)
        session.state.setdefault("pending_delete_id", "")
        session.state.setdefault("pending_delete_ref", "")

        session.state.setdefault(
            "form",
            {
                "client": "",
                "amount": "",
                "status": "pending",
                "notes": "",
                "send_email": True,
                "auto_remind": False,
            },
        )
        session.state.setdefault("errors", {"client": "", "amount": "", "status": ""})

        session.state.setdefault("active_preset", initial_preset)
        session.state.setdefault("pref_notifications", True)
        session.state.setdefault("pref_auto_ref", True)
        session.state.setdefault("workspace_name", "Atelier Nord")
        session.state.setdefault("workspace_currency", "EUR")

        session.state.setdefault("show_code_modal", False)
        _populate_code_inspector(session, "dashboard")

    @app.action
    async def toggle_theme(session: Session) -> None:
        """Bascule le mode clair/sombre dans la démo."""
        current = session.state.get("theme_mode", "light")
        next_mode = "dark" if current != "dark" else "light"
        await session.set_theme(next_mode)

    return app
