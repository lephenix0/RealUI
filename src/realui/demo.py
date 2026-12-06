from __future__ import annotations

import importlib.resources as pkg_resources
from datetime import datetime
from pathlib import Path
from typing import Any

from realui.api import RealUI
from realui.design import VALID_PRESETS
from realui.router import Router
from realui.session import Session

# Symboles de devises supportés par la démo
_CURRENCY_SYMBOLS: dict[str, str] = {
    "EUR": "€",
    "USD": "$",
    "CHF": "CHF",
}

# Libellés lisibles pour les filtres d'historique
_HISTORY_FILTER_LABELS: dict[str, str] = {
    "all": "Tous",
    "invoice": "Factures",
    "system": "Système",
}

# Extraits courts affichés dans l'onglet « Réaction / Action » de l'inspecteur
_ACTION_SNIPPETS: dict[str, tuple[str, str, str]] = {
    "dashboard": (
        "Tableau de bord des factures",
        "actions/invoices.py — send_invoice, open_print & confirm_delete",
        '@router.action\n'
        'async def send_invoice(session: Session, arg: str = "") -> None:\n'
        '    inv = next((i for i in session.state["invoices"] if i["id"] == arg), None)\n'
        '    if inv is None:\n'
        '        return\n'
        '    _record_history(session, "invoice", "Envoi", "primary", inv["ref"],\n'
        '                    f\'Envoyée à {inv["client"]}\')\n'
        '    await session.render()\n'
        '    await session.notify(f\'Facture {inv["ref"]} envoyée à {inv["client"]}.\')',
    ),
    "create": (
        "Formulaire de création",
        "actions/invoices.py — create_invoice",
        '@router.action\n'
        'async def create_invoice(session: Session) -> None:\n'
        '    client = str(await session.get_value("client")).strip()\n'
        '    amount = float(await session.get_value("amount"))\n'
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
    "history": (
        "Historique chronologique",
        "actions/history.py — filter_history & reset_history",
        '@router.action\n'
        'async def filter_history(session: Session, arg: str = "all") -> None:\n'
        '    session.state["history_filter"] = arg\n'
        '    _filter_history_list(session)\n'
        '    await session.render()',
    ),
    "settings": (
        "Paramètres & Apparence",
        "actions/settings.py — set_preset, toggle_pref & set_currency",
        '@router.action\n'
        'async def set_preset(session: Session, arg: str = "") -> None:\n'
        '    app.set_theme_overrides(preset=arg)\n'
        '    session.state["active_preset"] = arg\n'
        '    await session.render()\n'
        '    await session.notify(f"Preset appliqué : {arg}", tone="info")',
    ),
}


def _format_amount(amount: float, currency: str = "EUR") -> str:
    """Formate proprement un montant selon la devise active."""
    symbol = _CURRENCY_SYMBOLS.get(currency, "€")
    return f"{amount:,.0f} {symbol}".replace(",", " ")


def _recompute_invoice_metrics(session: Session) -> None:
    """Met à jour les compteurs, libellés de montants et listes filtrées."""
    currency = str(session.state.get("workspace_currency", "EUR"))
    session.state["currency_symbol"] = _CURRENCY_SYMBOLS.get(currency, "€")

    invoices: list[dict[str, Any]] = session.state.get("invoices", [])
    for inv in invoices:
        inv["amount_label"] = _format_amount(float(inv.get("amount", 0.0)), currency)

    paid = [inv for inv in invoices if inv.get("status") == "paid"]
    pending = [inv for inv in invoices if inv.get("status") != "paid"]
    total = sum(float(inv.get("amount", 0.0)) for inv in invoices)

    session.state["invoices_count"] = str(len(invoices))
    session.state["paid_invoices"] = paid
    session.state["pending_invoices"] = pending
    session.state["kpi_paid_count"] = str(len(paid))
    session.state["kpi_pending_count"] = str(len(pending))
    session.state["kpi_total_amount"] = _format_amount(total, currency)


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


def _filter_history_list(session: Session) -> None:
    """Filtre le journal chronologique selon `history_filter`."""
    active_filter = str(session.state.get("history_filter", "all"))
    if active_filter not in _HISTORY_FILTER_LABELS:
        active_filter = "all"
    session.state["history_filter"] = active_filter
    session.state["history_filter_label"] = _HISTORY_FILTER_LABELS[active_filter]

    entries: list[dict[str, str]] = session.state.get("history", [])
    session.state["history_count"] = str(len(entries))
    if active_filter == "all":
        session.state["filtered_history"] = list(entries)
    else:
        session.state["filtered_history"] = [
            item for item in entries if item.get("kind") == active_filter
        ]


def _record_history(
    session: Session,
    *,
    kind: str,
    type_label: str,
    variant: str,
    ref: str,
    detail: str,
) -> None:
    """Insère un événement chronologique en tête de l'historique de session."""
    entries: list[dict[str, str]] = session.state.setdefault("history", [])
    entries.insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "kind": kind,
            "type_label": type_label,
            "variant": variant,
            "ref": ref,
            "detail": detail,
        },
    )
    _filter_history_list(session)


def _default_history_entries() -> list[dict[str, str]]:
    """Retourne les entrées initiales du journal d'événements de la démo."""
    return [
        {
            "time": "09:15:00",
            "kind": "invoice",
            "type_label": "Création",
            "variant": "primary",
            "ref": "FAC-202602",
            "detail": "Facture émise pour Studio Horizon (890 €)",
        },
        {
            "time": "09:00:00",
            "kind": "invoice",
            "type_label": "Paiement",
            "variant": "success",
            "ref": "FAC-202601",
            "detail": "Règlement confirmé pour Atelier Nord (420 €)",
        },
    ]


def create_demo_app(*, preset: str | None = None) -> RealUI:
    """
    Construit la vitrine interactive de facturation en 5 écrans directement depuis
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

        ref = f"FAC-{202600 + seq}"
        currency = str(session.state.get("workspace_currency", "EUR"))
        is_paid = status == "paid"
        invoices.insert(
            0,
            {
                "id": f"inv_{seq}",
                "ref": ref,
                "client": client,
                "amount": amount_val,
                "amount_label": _format_amount(amount_val, currency),
                "status": "paid" if is_paid else "pending",
                "status_label": "Payée" if is_paid else "En attente",
                "variant": "success" if is_paid else "primary",
                "notes": notes,
            },
        )
        _recompute_invoice_metrics(session)
        _record_history(
            session,
            kind="invoice",
            type_label="Création",
            variant="success" if is_paid else "primary",
            ref=ref,
            detail=f"Nouvelle facture pour {client} ({_format_amount(amount_val, currency)})",
        )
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
    async def send_invoice(session: Session, arg: str = "") -> None:
        """Envoie la facture sélectionnée au client et trace l'action dans l'historique."""
        invoices: list[dict[str, Any]] = session.state.get("invoices", [])
        target = next((inv for inv in invoices if inv["id"] == arg), None)
        if target is None:
            return
        _record_history(
            session,
            kind="invoice",
            type_label="Envoi",
            variant="primary",
            ref=target["ref"],
            detail=f"Facture {target['ref']} envoyée à {target['client']}",
        )
        await session.render()
        await session.notify(
            f"Facture {target['ref']} envoyée à {target['client']}.",
            tone="success",
        )

    @demo_router.action
    async def open_print(session: Session, arg: str = "") -> None:
        """Ouvre la modale « Aperçu avant impression » pour la facture sélectionnée."""
        invoices: list[dict[str, Any]] = session.state.get("invoices", [])
        target = next((inv for inv in invoices if inv["id"] == arg), None)
        if target is None:
            return
        session.state["print_invoice"] = dict(target)
        session.state["show_print_modal"] = True
        await session.render()

    @demo_router.action
    async def close_print(session: Session) -> None:
        """Ferme la modale d'aperçu avant impression."""
        session.state["show_print_modal"] = False
        await session.render()

    @demo_router.action
    async def confirm_print(session: Session) -> None:
        """Simule le lancement d'impression, ferme la modale et trace dans l'historique."""
        inv = session.state.get("print_invoice") or {}
        ref = str(inv.get("ref", "FAC"))
        client = str(inv.get("client", "Client"))
        session.state["show_print_modal"] = False
        _record_history(
            session,
            kind="invoice",
            type_label="Impression",
            variant="secondary",
            ref=ref,
            detail=f"Aperçu imprimé pour {client}",
        )
        await session.render()
        await session.notify(f"Impression lancée pour {ref}.", tone="info")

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
        """Supprime la facture confirmée, met à jour les totaux et journalise."""
        target_id = str(session.state.get("pending_delete_id", ""))
        target_ref = str(session.state.get("pending_delete_ref", ""))
        invoices: list[dict[str, Any]] = session.state.get("invoices", [])
        removed = next((inv for inv in invoices if inv["id"] == target_id), None)
        session.state["invoices"] = [inv for inv in invoices if inv["id"] != target_id]
        session.state["show_delete_modal"] = False
        session.state["pending_delete_id"] = ""
        session.state["pending_delete_ref"] = ""
        _recompute_invoice_metrics(session)
        if removed is not None or target_ref:
            ref_label = removed["ref"] if removed else target_ref
            client_label = removed["client"] if removed else "Client"
            _record_history(
                session,
                kind="invoice",
                type_label="Suppression",
                variant="danger",
                ref=ref_label,
                detail=f"Facture {ref_label} ({client_label}) supprimée",
            )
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
        _record_history(
            session,
            kind="system",
            type_label="Client",
            variant="success",
            ref="CRM",
            detail=f"Nouveau client ajouté : {name} ({email})",
        )
        await session.render()
        await session.notify("Client ajouté au répertoire.", tone="success")

    @demo_router.action
    async def filter_history(session: Session, arg: str = "all") -> None:
        """Filtre le journal d'événements par catégorie (`all`, `invoice`, `system`)."""
        session.state["history_filter"] = arg or "all"
        _filter_history_list(session)
        await session.render()

    @demo_router.action
    async def reset_history(session: Session) -> None:
        """Réinitialise le journal de démonstration avec ses événements d'origine."""
        session.state["history"] = _default_history_entries()
        session.state["history_filter"] = "all"
        _filter_history_list(session)
        await session.render()
        await session.notify("Journal réinitialisé.", tone="info")

    @demo_router.action
    async def set_preset(session: Session, arg: str = "") -> None:
        """Bascule le preset visuel en direct (`linear`, `real`, `material`)."""
        if arg not in VALID_PRESETS:
            return
        app.set_theme_overrides(preset=arg)
        session.state["active_preset"] = arg
        _record_history(
            session,
            kind="system",
            type_label="Apparence",
            variant="secondary",
            ref=arg.upper(),
            detail=f"Preset visuel basculé vers {arg}",
        )
        await session.render()
        await session.notify(f"Preset visuel appliqué : {arg}", tone="info")

    @demo_router.action
    async def toggle_pref(session: Session) -> None:
        """Enregistre les préférences de confort/accessibilité et applique la densité."""
        compact = session.get_bool("pref_compact_tables", False)
        reduce_motion = session.get_bool("pref_reduce_motion", False)
        high_contrast = session.get_bool("pref_high_contrast", False)
        session.state["pref_compact_tables"] = compact
        session.state["pref_reduce_motion"] = reduce_motion
        session.state["pref_high_contrast"] = high_contrast
        session.state["pref_notifications"] = session.get_bool("pref_notifications", True)
        session.state["pref_auto_ref"] = session.get_bool("pref_auto_ref", True)
        app.set_theme_overrides(density="compact" if compact else "comfortable")
        _record_history(
            session,
            kind="system",
            type_label="Confort",
            variant="secondary",
            ref="PREF",
            detail=(
                f"Tableaux {'compacts' if compact else 'aérés'}"
                f"{', animations réduites' if reduce_motion else ''}"
                f"{', contraste renforcé' if high_contrast else ''}"
            ),
        )
        await session.render()
        await session.notify("Préférence mise à jour.", tone="success")

    @demo_router.action
    async def set_currency(session: Session, arg: str = "") -> None:
        """Change la devise active en direct et recalcule les montants affichés."""
        currency = (arg or str(await session.get_value("comfort_currency"))).strip().upper()
        if currency not in _CURRENCY_SYMBOLS:
            currency = "EUR"
        session.state["workspace_currency"] = currency
        _recompute_invoice_metrics(session)
        _record_history(
            session,
            kind="system",
            type_label="Devise",
            variant="primary",
            ref=currency,
            detail=f"Devise active définie sur {currency}",
        )
        await session.render()
        await session.notify(f"Devise appliquée : {currency}", tone="info")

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
        _recompute_invoice_metrics(session)
        _record_history(
            session,
            kind="system",
            type_label="Paramètres",
            variant="success",
            ref="ORG",
            detail=f"Espace mis à jour : {name} ({currency})",
        )
        await session.render()
        await session.notify("Paramètres enregistrés.", tone="success")

    @demo_router.action
    async def logout(session: Session) -> None:
        """Simule la déconnexion utilisateur de la démo et journalise l'événement."""
        _record_history(
            session,
            kind="system",
            type_label="Session",
            variant="secondary",
            ref="AUTH",
            detail="Déconnexion de Camille Laurent (mode démo conservé)",
        )
        await session.render()
        await session.notify("Session déconnectée (mode démo actif).", tone="info")

    app.include(demo_router)

    @app.on_connect
    async def init_demo_session(session: Session) -> None:
        """Initialise les factures, clients, historique, modales et inspecteur."""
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
                "notes": "Audit ergonomique et prototype Real UI",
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
                "notes": "Intégration back-office facturation",
            },
        ]
        default_clients = [
            {"name": "Atelier Nord", "email": "compta@atelier-nord.fr", "city": "Paris"},
            {"name": "Studio Horizon", "email": "factures@horizon.io", "city": "Nantes"},
        ]

        session.state.setdefault("workspace_name", "Atelier Nord")
        session.state.setdefault("workspace_currency", "EUR")
        session.state.setdefault("invoices", default_invoices)
        session.state.setdefault("next_invoice_seq", 3)
        _recompute_invoice_metrics(session)

        clients = session.state.setdefault("clients", default_clients)
        session.state.setdefault("clients_count", str(len(clients)))
        session.state.setdefault("client_query", "")
        _filter_clients_list(session)
        session.state.setdefault("client_form", {"name": "", "email": ""})
        session.state.setdefault("client_errors", {"name": "", "email": ""})

        session.state.setdefault("history", _default_history_entries())
        session.state.setdefault("history_filter", "all")
        _filter_history_list(session)

        session.state.setdefault("active_tab", "all")
        session.state.setdefault("show_delete_modal", False)
        session.state.setdefault("pending_delete_id", "")
        session.state.setdefault("pending_delete_ref", "")
        session.state.setdefault("show_print_modal", False)
        session.state.setdefault(
            "print_invoice",
            {
                "ref": "",
                "client": "",
                "amount_label": "",
                "status_label": "",
                "variant": "primary",
                "notes": "",
            },
        )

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

        session.state.setdefault("theme_mode", "light")
        session.state.setdefault("is_dark_mode", False)
        session.state.setdefault("active_preset", initial_preset)
        session.state.setdefault("pref_compact_tables", False)
        session.state.setdefault("pref_reduce_motion", False)
        session.state.setdefault("pref_high_contrast", False)
        session.state.setdefault("pref_notifications", True)
        session.state.setdefault("pref_auto_ref", True)

        session.state.setdefault("show_code_modal", False)
        _populate_code_inspector(session, "dashboard")

    @app.action
    async def toggle_theme(session: Session, arg: str = "") -> None:
        """Bascule le mode clair/sombre et synchronise l'interrupteur de la barre latérale."""
        current = session.state.get("theme_mode", "light")
        if arg in ("light", "dark"):
            next_mode = arg
        else:
            next_mode = "dark" if current != "dark" else "light"
        session.state["is_dark_mode"] = next_mode == "dark"
        await session.set_theme(next_mode)
        await session.render()

    return app
