from __future__ import annotations

import html
import re
from typing import Any

from realui.design import (
    RADIUS_SCALE,
    SHADOW_SCALE,
    SPACING_SCALE,
    build_stylesheet,
    render_icon_svg,
    resolve_theme_meta,
)
from realui.ir import UINode, UIScreenIR, evaluate_screen
from realui.parser import Document, RealUISyntaxError
from realui.project import RealUIProject

TAG_MAP: dict[str, tuple[str, str]] = {
    "screen": ("section", "rui-screen"),
    "header": ("header", "rui-header"),
    "body": ("main", "rui-body"),
    "card": ("div", "rui-card"),
    "row": ("div", "rui-row"),
    "column": ("div", "rui-column"),
    "title": ("h1", "rui-title"),
    "text": ("p", "rui-text"),
    "badge": ("span", "rui-badge"),
}

RUNTIME_CSS = """
.rui-hidden { display: none !important; }
#rui-toast-container {
  position: fixed;
  top: 1rem;
  right: 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  z-index: 9998;
}
.rui-toast {
  padding: 0.75rem 1rem;
  border-radius: 8px;
  font-size: 0.9rem;
  font-weight: 500;
  background: #1e293b;
  color: #f8fafc;
  border: 1px solid #334155;
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.25);
  animation: ruiFadeIn 0.15s ease-out;
}
.rui-toast-success { border-left: 4px solid #22c55e; }
.rui-toast-error { border-left: 4px solid #ef4444; }
.rui-toast-info { border-left: 4px solid #3b82f6; }
#rui-dev-badge {
  position: fixed;
  bottom: 0.85rem;
  right: 0.85rem;
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.35rem 0.75rem;
  border-radius: 9999px;
  font-size: 0.75rem;
  font-weight: 600;
  font-family: var(--rui-font-mono);
  background: rgba(15, 23, 42, 0.9);
  color: #e2e8f0;
  border: 1px solid #334155;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
  z-index: 9997;
}
.rui-dot { width: 8px; height: 8px; border-radius: 9999px; background: #22c55e; }
.rui-dot-warn { background: #f59e0b; }
.rui-dot-err { background: #ef4444; }
#rui-error-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.95);
  color: #f8fafc;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 3rem 1.5rem;
  z-index: 9999;
  font-family: var(--rui-font-mono);
}
#rui-error-overlay.rui-hidden { display: none !important; }
.rui-error-box {
  max-width: 780px;
  width: 100%;
  background: #1e293b;
  border-left: 4px solid #ef4444;
  padding: 1.5rem;
  border-radius: 8px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.4);
}
.rui-error-tag {
  display: inline-block;
  background: #ef4444;
  color: #ffffff;
  padding: 0.2rem 0.6rem;
  border-radius: 4px;
  font-size: 0.8rem;
  font-weight: 700;
}
.rui-error-loc { color: #94a3b8; margin-top: 0.75rem; font-size: 0.9rem; }
.rui-error-msg { font-size: 1.05rem; margin-top: 1rem; color: #fca5a5; white-space: pre-wrap; }
@keyframes ruiFadeIn {
  from { opacity: 0; transform: translateY(-6px); }
  to { opacity: 1; transform: translateY(0); }
}
"""


def _esc(value: object) -> str:
    """Échappe systématiquement les chaînes pour prévenir les failles XSS."""
    return html.escape(str(value), quote=True)


def _build_classes_and_inline_style(
    base_cls: str, tag: str, props: dict[str, Any]
) -> tuple[str, str]:
    """Assemble les classes CSS sémantiques, les styles réutilisables et les espacements."""
    classes = [base_cls]
    inline: list[str] = []

    apply_names = str(props.get("apply", "")).split()
    for name in apply_names:
        if name == "collapsed-only":
            classes.append("rui-collapsed-only")
        elif name == "sidebar-footer":
            classes.append("rui-sidebar-footer")
        elif name == "kpi-grid":
            classes.append("rui-kpi-grid")
        elif re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            classes.append(f"rui-style-{name}")

    if props.get("hidden") is True:
        classes.append("rui-hidden")
    if props.get("mono") is True:
        classes.append("rui-mono")

    if "layout" in props:
        classes.append(f"rui-layout-{_esc(props['layout'])}")
    if "align" in props:
        classes.append(f"rui-align-{_esc(props['align'])}")
    if "size" in props and tag not in ("icon", "modal", "avatar"):
        classes.append(f"rui-size-{_esc(props['size'])}")
    if "weight" in props:
        classes.append(f"rui-weight-{_esc(props['weight'])}")
    if "tone" in props:
        classes.append(f"rui-tone-{_esc(props['tone'])}")
    if tag == "button":
        variant = str(props.get("variant", "secondary"))
        classes.append(f"rui-btn-{_esc(variant)}")
    if tag == "badge" and "variant" in props:
        classes.append(f"rui-badge-{_esc(props['variant'])}")

    if "padding" in props:
        val = SPACING_SCALE.get(str(props["padding"]))
        if val:
            inline.append(f"padding:{val}")
    if "gap" in props and isinstance(props["gap"], int):
        inline.append(f"gap:{props['gap'] * 0.25}rem")
    if "shadow" in props:
        val = SHADOW_SCALE.get(str(props["shadow"]))
        if val:
            inline.append(f"box-shadow:{val}")
    if "rounded" in props:
        val = RADIUS_SCALE.get(str(props["rounded"]))
        if val:
            inline.append(f"border-radius:{val}")

    return " ".join(classes), ";".join(inline)


def render_ir_node_html(node: UINode, *, preset: str = "real") -> str:
    """Adaptateur Web : traduit un UINode abstrait déjà évalué en balise HTML sécurisée."""
    props = node.props
    text = node.text

    if node.type == "error_boundary":
        # Affiche un encart d'erreur isolée sans interrompre le reste de la page
        title_text = _esc(props.get("title", "Erreur Real UI"))
        msg_text = _esc(text or "")
        return (
            '<div class="rui-error-boundary" role="alert">'
            f'<div class="rui-error-boundary-title">{title_text}</div>'
            f'<p class="rui-error-boundary-msg">{msg_text}</p>'
            "</div>"
        )

    if node.type == "icon":
        return render_icon_svg(
            name=text or "",
            size=int(props.get("size", 20)),
            preset=preset,
        )

    if node.type == "code":
        # Bloc de code source avec bouton « Copier » CSP-safe
        lang = str(props.get("language", "")).strip()
        title_str = str(props.get("title", "")).strip()
        header_title = title_str or lang or "code"
        cls, inline = _build_classes_and_inline_style(
            "rui-code-block", node.type, props
        )
        code_attrs: list[str] = []
        if node.id is not None:
            code_attrs.append(f'id="{_esc(node.id)}"')
        code_attrs.append(f'class="{cls}"')
        if inline:
            code_attrs.append(f'style="{inline}"')
        if lang:
            code_attrs.append(f'data-language="{_esc(lang)}"')

        copy_btn = (
            '<button type="button" class="rui-code-copy" data-rui-copy-code="1">Copier</button>'
            if props.get("copyable", True) is True
            else ""
        )
        return (
            f'<div {" ".join(code_attrs)}>'
            '<div class="rui-code-header">'
            f'<span class="rui-code-title">{_esc(header_title)}</span>'
            f"{copy_btn}"
            "</div>"
            f'<pre class="rui-code-pre"><code>{_esc(text or "")}</code></pre>'
            "</div>"
        )

    attrs: list[str] = []
    if node.id is not None and node.type not in ("checkbox", "switch"):
        attrs.append(f'id="{_esc(node.id)}"')

    if node.type == "form":
        # Conteneur de formulaire soumis en un seul événement WebSocket groupé
        cls, inline = _build_classes_and_inline_style("rui-form", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append('data-rui-form="1"')
        if "action" in props and props["action"]:
            attrs.append(f'data-action="{_esc(props["action"])}"')
        attrs.append("novalidate")
        children_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f"<form {' '.join(attrs)}>{children_html}</form>"

    if node.type == "label":
        cls, inline = _build_classes_and_inline_style("rui-label", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "for" in props:
            attrs.append(f'for="{_esc(props["for"])}"')
        return f"<label {' '.join(attrs)}>{_esc(text or '')}</label>"

    def _wrap_form_field(
        field_id: str | None,
        field_label: Any,
        error_msg: str,
        control_html: str,
        *,
        is_required: bool = False,
        always_wrap: bool = False,
    ) -> str:
        """Assemble proprement le conteneur `.rui-field`, le libellé (avec `*` si requis) et l'erreur."""
        if not always_wrap and field_label is None and not error_msg:
            return control_html
        for_attr = f' for="{_esc(field_id)}"' if field_id is not None else ""
        req_badge = (
            '<span class="rui-required" aria-hidden="true">*</span>'
            if is_required
            else ""
        )
        label_html = (
            f'<label class="rui-label"{for_attr}>{_esc(field_label)}{req_badge}</label>'
            if field_label is not None
            else ""
        )
        err_html = (
            f'<span class="rui-field-error">{_esc(error_msg)}</span>'
            if error_msg
            else ""
        )
        return f'<div class="rui-field">{label_html}{control_html}{err_html}</div>'

    if node.type == "input":
        error_msg = str(props.get("error") or "").strip()
        field_label = props.get("label")
        is_required = props.get("required") is True
        base_cls = "rui-input rui-field-invalid" if error_msg else "rui-input"
        cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append(f'type="{_esc(props.get("type", "text"))}"')
        if node.id is not None:
            attrs.append(f'name="{_esc(node.id)}"')
            attrs.append(f'data-input-id="{_esc(node.id)}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        if "value" in props:
            attrs.append(f'value="{_esc(props["value"])}"')
        if is_required:
            attrs.append("required")
            attrs.append('aria-required="true"')
        if props.get("disabled") is True:
            attrs.append("disabled")
        if error_msg:
            attrs.append('aria-invalid="true"')
        control_html = f"<input {' '.join(attrs)} />"
        return _wrap_form_field(
            node.id,
            field_label,
            error_msg,
            control_html,
            is_required=is_required,
        )

    if node.type == "textarea":
        error_msg = str(props.get("error") or "").strip()
        field_label = props.get("label")
        is_required = props.get("required") is True
        base_cls = (
            "rui-input rui-textarea rui-field-invalid"
            if error_msg
            else "rui-input rui-textarea"
        )
        cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if node.id is not None:
            attrs.append(f'name="{_esc(node.id)}"')
            attrs.append(f'data-input-id="{_esc(node.id)}"')
        if "placeholder" in props:
            attrs.append(f'placeholder="{_esc(props["placeholder"])}"')
        attrs.append(f'rows="{int(props.get("rows", 4))}"')
        if is_required:
            attrs.append("required")
            attrs.append('aria-required="true"')
        if props.get("disabled") is True:
            attrs.append("disabled")
        if error_msg:
            attrs.append('aria-invalid="true"')
        control_html = f"<textarea {' '.join(attrs)}>{_esc(props.get('value', ''))}</textarea>"
        return _wrap_form_field(
            node.id,
            field_label,
            error_msg,
            control_html,
            is_required=is_required,
        )

    if node.type == "select":
        error_msg = str(props.get("error") or "").strip()
        field_label = props.get("label")
        is_required = props.get("required") is True
        base_cls = (
            "rui-input rui-select rui-field-invalid"
            if error_msg
            else "rui-input rui-select"
        )
        cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if node.id is not None:
            attrs.append(f'name="{_esc(node.id)}"')
            attrs.append(f'data-input-id="{_esc(node.id)}"')
        if "action" in props and props["action"]:
            attrs.append(f'data-change-action="{_esc(props["action"])}"')
        if is_required:
            attrs.append("required")
            attrs.append('aria-required="true"')
        if props.get("disabled") is True:
            attrs.append("disabled")
        if error_msg:
            attrs.append('aria-invalid="true"')
        options_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        control_html = f"<select {' '.join(attrs)}>{options_html}</select>"
        return _wrap_form_field(
            node.id,
            field_label,
            error_msg,
            control_html,
            is_required=is_required,
            always_wrap=True,
        )

    if node.type == "option":
        opt_value = str(props.get("value", text or ""))
        sel_attr = " selected" if props.get("selected") is True else ""
        dis_attr = " disabled" if props.get("disabled") is True else ""
        return f'<option value="{_esc(opt_value)}"{sel_attr}{dis_attr}>{_esc(text or "")}</option>'

    if node.type == "checkbox":
        cls, inline = _build_classes_and_inline_style(
            "rui-check rui-checkbox", node.type, props
        )
        wrapper_attrs = [f'class="{cls}"']
        if inline:
            wrapper_attrs.append(f'style="{inline}"')

        input_attrs = ['type="checkbox"', 'class="rui-check-input"', 'data-bool-input="1"']
        if node.id is not None:
            input_attrs.append(f'id="{_esc(node.id)}"')
            input_attrs.append(f'name="{_esc(node.id)}"')
            input_attrs.append(f'data-input-id="{_esc(node.id)}"')
        if "action" in props and props["action"]:
            input_attrs.append(f'data-change-action="{_esc(props["action"])}"')
        if props.get("checked") is True:
            input_attrs.append("checked")
        if props.get("disabled") is True:
            input_attrs.append("disabled")

        return (
            f"<label {' '.join(wrapper_attrs)}>"
            f"<input {' '.join(input_attrs)} />"
            f'<span class="rui-check-label">{_esc(text or "")}</span>'
            f"</label>"
        )

    if node.type == "switch":
        cls, inline = _build_classes_and_inline_style("rui-switch", node.type, props)
        wrapper_attrs = [f'class="{cls}"']
        if inline:
            wrapper_attrs.append(f'style="{inline}"')

        input_attrs = [
            'type="checkbox"',
            'role="switch"',
            'class="rui-switch-input"',
            'data-bool-input="1"',
        ]
        if node.id is not None:
            input_attrs.append(f'id="{_esc(node.id)}"')
            input_attrs.append(f'name="{_esc(node.id)}"')
            input_attrs.append(f'data-input-id="{_esc(node.id)}"')
        if "action" in props and props["action"]:
            input_attrs.append(f'data-change-action="{_esc(props["action"])}"')
        if props.get("checked") is True:
            input_attrs.append("checked")
        if props.get("disabled") is True:
            input_attrs.append("disabled")

        return (
            f"<label {' '.join(wrapper_attrs)}>"
            f"<input {' '.join(input_attrs)} />"
            '<span class="rui-switch-track" aria-hidden="true">'
            '<span class="rui-switch-thumb"></span>'
            "</span>"
            f'<span class="rui-switch-label">{_esc(text or "")}</span>'
            "</label>"
        )

    if node.type == "button":
        cls, inline = _build_classes_and_inline_style("rui-btn", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        btn_type = str(props.get("type", "button"))
        attrs.append(f'type="{_esc(btn_type)}"')
        if props.get("disabled") is True:
            attrs.append("disabled")
        if "action" in props:
            attrs.append(f'data-action="{_esc(props["action"])}"')
        if "arg" in props:
            attrs.append(f'data-arg="{_esc(props["arg"])}"')
        if "navigate" in props:
            attrs.append(f'data-navigate="{_esc(props["navigate"])}"')
        return f"<button {' '.join(attrs)}>{_esc(text or '')}</button>"

    # 1. Coque applicative (`shell`) et barre latérale (`sidebar` / `nav_item`)
    if node.type == "shell":
        cls, inline = _build_classes_and_inline_style("rui-shell", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        has_sidebar = any(child.type == "sidebar" for child in node.children)
        mobile_controls = ""
        if has_sidebar:
            menu_icon = render_icon_svg("menu", size=18, preset=preset)
            mobile_controls = (
                '<button type="button" class="rui-sidebar-toggle" '
                'aria-label="Ouvrir le menu" data-rui-sidebar-toggle="1">'
                f"{menu_icon}</button>"
                '<div class="rui-sidebar-backdrop" data-rui-sidebar-backdrop="1"></div>'
            )
        children_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f"<div {' '.join(attrs)}>{mobile_controls}{children_html}</div>"

    if node.type == "sidebar":
        width = str(props.get("width", "md"))
        is_collapsible = props.get("collapsible") is True
        cls, inline = _build_classes_and_inline_style(
            f"rui-sidebar rui-sidebar-{_esc(width)}", node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append('data-rui-sidebar="1"')
        if is_collapsible:
            attrs.append('data-collapsible="true"')

        header_html = ""
        sb_title = props.get("title")
        sb_subtitle = props.get("subtitle")
        if sb_title is not None or sb_subtitle is not None or is_collapsible:
            close_icon = render_icon_svg("x", size=16, preset=preset)
            collapse_btn = ""
            if is_collapsible:
                collapse_icon = render_icon_svg("panel-left", size=16, preset=preset)
                collapse_btn = (
                    '<button type="button" class="rui-sidebar-toggle" '
                    'data-rui-toggle-sidebar="1" '
                    'aria-label="Replier la barre latérale" '
                    'aria-expanded="true" '
                    'title="Replier / Déplier la barre latérale">'
                    f"{collapse_icon}</button>"
                )
            title_block = (
                f'<div class="rui-sidebar-title">{_esc(sb_title)}</div>'
                if sb_title is not None
                else ""
            )
            sub_block = (
                f'<div class="rui-sidebar-subtitle">{_esc(sb_subtitle)}</div>'
                if sb_subtitle is not None
                else ""
            )
            header_html = (
                '<div class="rui-sidebar-header">'
                f'<div class="rui-sidebar-brand">{title_block}{sub_block}</div>'
                '<div class="rui-sidebar-actions">'
                f"{collapse_btn}"
                '<button type="button" class="rui-sidebar-close" '
                'aria-label="Fermer le menu" data-rui-sidebar-toggle="1">'
                f"{close_icon}</button>"
                "</div>"
                "</div>"
            )

        nav_children = [c for c in node.children if c.type != "sidebar_footer"]
        footer_children = [c for c in node.children if c.type == "sidebar_footer"]
        nav_html = "".join(
            render_ir_node_html(child, preset=preset) for child in nav_children
        )
        footer_html = "".join(
            render_ir_node_html(child, preset=preset) for child in footer_children
        )
        return (
            f'<aside {" ".join(attrs)}>{header_html}'
            f'<nav class="rui-sidebar-nav">{nav_html}</nav>'
            f"{footer_html}</aside>"
        )

    if node.type == "sidebar_footer":
        cls, inline = _build_classes_and_inline_style(
            "rui-sidebar-footer", node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        children_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f'<div {" ".join(attrs)}>{children_html}</div>'

    if node.type == "avatar":
        initials = _esc((text or "").strip() or "?")
        name_val = props.get("name")
        role_val = props.get("role")
        size = str(props.get("size", "md"))
        circle_html = (
            f'<span class="rui-avatar-circle rui-avatar-{_esc(size)}">{initials}</span>'
        )
        is_interactive = "action" in props or "navigate" in props
        base_cls = "rui-avatar-btn" if is_interactive else "rui-avatar-block"
        cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')

        meta_parts: list[str] = []
        if name_val is not None and str(name_val).strip() and (not is_interactive or role_val):
            meta_parts.append(f'<span class="rui-avatar-name">{_esc(name_val)}</span>')
        if role_val is not None and str(role_val).strip():
            meta_parts.append(f'<span class="rui-avatar-role">{_esc(role_val)}</span>')
        meta_html = (
            f'<span class="rui-avatar-meta">{"".join(meta_parts)}</span>'
            if meta_parts
            else ""
        )

        if is_interactive:
            attrs.append('type="button"')
            label_title = str(name_val or text or "Profil")
            attrs.append(f'aria-label="{_esc(label_title)}"')
            attrs.append(f'title="{_esc(label_title)}"')
            if "action" in props:
                attrs.append(f'data-action="{_esc(props["action"])}"')
            if "arg" in props:
                attrs.append(f'data-arg="{_esc(props["arg"])}"')
            if "navigate" in props:
                attrs.append(f'data-navigate="{_esc(props["navigate"])}"')
            return f'<button {" ".join(attrs)}>{circle_html}{meta_html}</button>'

        return f'<div {" ".join(attrs)}>{circle_html}{meta_html}</div>'

    if node.type == "nav_item":
        is_active = props.get("active") is True
        has_toggle = "checked" in props
        is_checked = props.get("checked") is True
        nav_classes = ["rui-nav-item"]
        if is_active:
            nav_classes.append("is-active")
        if has_toggle:
            nav_classes.append("rui-nav-item-toggle")
            if is_checked:
                nav_classes.append("is-checked")
        cls, inline = _build_classes_and_inline_style(
            " ".join(nav_classes), node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append('type="button"')
        attrs.append(f'title="{_esc(text or "")}"')
        if is_active:
            attrs.append('aria-current="page"')
        if has_toggle:
            attrs.append('data-rui-nav-toggle="1"')
            attrs.append(f'aria-pressed="{"true" if is_checked else "false"}"')
        if "navigate" in props:
            attrs.append(f'data-navigate="{_esc(props["navigate"])}"')
        if "action" in props:
            attrs.append(f'data-action="{_esc(props["action"])}"')
        if "arg" in props:
            attrs.append(f'data-arg="{_esc(props["arg"])}"')

        icon_name = str(props.get("icon") or "").strip()
        icon_checked_name = str(props.get("icon_checked") or "").strip()
        if has_toggle and icon_name and icon_checked_name:
            unchecked_svg = render_icon_svg(name=icon_name, size=16, preset=preset)
            checked_svg = render_icon_svg(name=icon_checked_name, size=16, preset=preset)
            icon_html = (
                f'<span class="rui-nav-icon rui-nav-icon-unchecked">{unchecked_svg}</span>'
                f'<span class="rui-nav-icon rui-nav-icon-checked">{checked_svg}</span>'
            )
        elif icon_name:
            icon_html = (
                '<span class="rui-nav-icon">'
                f'{render_icon_svg(name=icon_name, size=16, preset=preset)}'
                "</span>"
            )
        else:
            icon_html = ""

        badge_html = ""
        if "badge" in props and str(props["badge"]) != "":
            badge_html = f'<span class="rui-nav-badge">{_esc(props["badge"])}</span>'
        switch_html = (
            '<span class="rui-nav-switch" aria-hidden="true">'
            '<span class="rui-switch-track"><span class="rui-switch-thumb"></span></span>'
            "</span>"
            if has_toggle
            else ""
        )
        label_html = f'<span class="rui-nav-label">{_esc(text or "")}</span>'
        return f"<button {' '.join(attrs)}>{icon_html}{label_html}{badge_html}{switch_html}</button>"

    # 2. Tableau de données (`table`, `columns`, `col`, `table_row`, `cell`, `table_empty`)
    if node.type == "table":
        table_classes = ["rui-table"]
        if props.get("striped") is True:
            table_classes.append("rui-table-striped")
        if props.get("hover") is True:
            table_classes.append("rui-table-hover")
        if props.get("compact") is True:
            table_classes.append("rui-table-compact")
        cls, inline = _build_classes_and_inline_style(
            " ".join(table_classes), node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')

        col_groups = [c for c in node.children if c.type == "columns"]
        body_children = [c for c in node.children if c.type != "columns"]
        col_count = max(1, sum(len(cg.children) for cg in col_groups))

        thead_parts: list[str] = []
        for cg in col_groups:
            ths = "".join(render_ir_node_html(col, preset=preset) for col in cg.children)
            thead_parts.append(f"<tr>{ths}</tr>")
        thead_html = f"<thead>{''.join(thead_parts)}</thead>" if thead_parts else ""

        tbody_parts: list[str] = []
        for child in body_children:
            if child.type == "table_empty":
                empty_cls, empty_inline = _build_classes_and_inline_style(
                    "rui-table-empty", child.type, child.props
                )
                style_attr = f' style="{empty_inline}"' if empty_inline else ""
                tbody_parts.append(
                    f'<tr><td colspan="{col_count}" class="{empty_cls}"{style_attr}>'
                    f"{_esc(child.text or '')}</td></tr>"
                )
            else:
                tbody_parts.append(render_ir_node_html(child, preset=preset))
        tbody_html = f"<tbody>{''.join(tbody_parts)}</tbody>"
        return f'<div class="rui-table-wrap"><table {" ".join(attrs)}>{thead_html}{tbody_html}</table></div>'

    if node.type == "columns":
        ths = "".join(render_ir_node_html(child, preset=preset) for child in node.children)
        return f"<tr>{ths}</tr>"

    if node.type == "col":
        width = str(props.get("width", "auto"))
        cls, inline = _build_classes_and_inline_style(
            f"rui-th rui-col-{_esc(width)}", node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        return f"<th {' '.join(attrs)}>{_esc(text or '')}</th>"

    if node.type == "table_row":
        row_classes = ["rui-tr"]
        if props.get("active") is True:
            row_classes.append("is-active")
        if "action" in props:
            row_classes.append("rui-tr-clickable")
        cls, inline = _build_classes_and_inline_style(
            " ".join(row_classes), node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if "action" in props:
            attrs.append(f'data-action="{_esc(props["action"])}"')
        if "arg" in props:
            attrs.append(f'data-arg="{_esc(props["arg"])}"')
        cells_html = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f"<tr {' '.join(attrs)}>{cells_html}</tr>"

    if node.type == "cell":
        cls, inline = _build_classes_and_inline_style("rui-td", node.type, props)
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        if node.children:
            inner = "".join(
                render_ir_node_html(child, preset=preset) for child in node.children
            )
        else:
            inner = _esc(text or "")
        return f"<td {' '.join(attrs)}>{inner}</td>"

    if node.type == "table_empty":
        cls, inline = _build_classes_and_inline_style("rui-table-empty", node.type, props)
        style_attr = f' style="{inline}"' if inline else ""
        return f'<tr><td colspan="1" class="{cls}"{style_attr}>{_esc(text or "")}</td></tr>'

    # 3. Onglets (`tabs` / `tab`) avec bascule locale instantanée + action serveur optionnelle
    if node.type == "tabs":
        variant = str(props.get("variant", "underline"))
        tabs_id = str(props.get("id", node.id or "tabs"))
        cls, inline = _build_classes_and_inline_style(
            f"rui-tabs rui-tabs-{_esc(variant)}", node.type, props
        )
        attrs.append(f'class="{cls}"')
        if inline:
            attrs.append(f'style="{inline}"')
        attrs.append(f'data-rui-tabs="{_esc(tabs_id)}"')
        if "action" in props and props["action"]:
            attrs.append(f'data-tabs-action="{_esc(props["action"])}"')

        triggers_html: list[str] = []
        panels_html: list[str] = []
        for child in node.children:
            if child.type != "tab":
                continue
            tab_props = child.props
            tab_id = str(tab_props.get("id", child.id or ""))
            tab_label = str(tab_props.get("label", ""))
            is_active = bool(tab_props.get("is_active", False))
            trig_cls = "rui-tab-trigger is-active" if is_active else "rui-tab-trigger"
            aria_sel = "true" if is_active else "false"
            tab_icon = (
                render_icon_svg(name=str(tab_props["icon"]), size=15, preset=preset)
                if tab_props.get("icon")
                else ""
            )
            tab_badge = (
                f'<span class="rui-tab-badge">{_esc(tab_props["badge"])}</span>'
                if tab_props.get("badge") not in (None, "")
                else ""
            )
            triggers_html.append(
                f'<button type="button" role="tab" class="{trig_cls}" '
                f'aria-selected="{aria_sel}" data-rui-tab-trigger="{_esc(tab_id)}">'
                f"{tab_icon}<span>{_esc(tab_label)}</span>{tab_badge}</button>"
            )

            panel_base = "rui-tab-panel" if is_active else "rui-tab-panel rui-hidden"
            panel_cls, panel_inline = _build_classes_and_inline_style(
                panel_base, child.type, tab_props
            )
            panel_style = f' style="{panel_inline}"' if panel_inline else ""
            panel_inner = "".join(
                render_ir_node_html(sub, preset=preset) for sub in child.children
            )
            panels_html.append(
                f'<div role="tabpanel" class="{panel_cls}"{panel_style} '
                f'data-rui-tab-panel="{_esc(tab_id)}">{panel_inner}</div>'
            )

        return (
            f'<div {" ".join(attrs)}>'
            f'<div class="rui-tablist" role="tablist">{"".join(triggers_html)}</div>'
            f'<div class="rui-tab-panels">{"".join(panels_html)}</div>'
            "</div>"
        )

    if node.type == "tab":
        panel_inner = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return f'<div class="rui-tab-panel" role="tabpanel">{panel_inner}</div>'

    # 4. Modale (`modal`) contrôlée par l'état `open`
    if node.type == "modal":
        if not props.get("open", False):
            return ""
        modal_id = str(props.get("id", node.id or "modal"))
        size = str(props.get("size", "md"))
        modal_title = str(props.get("title", ""))
        close_action = props.get("close_action")

        backdrop_attrs = [
            'class="rui-modal-backdrop"',
            f'data-rui-modal="{_esc(modal_id)}"',
            'role="dialog"',
            'aria-modal="true"',
            f'aria-labelledby="rui-modal-title-{_esc(modal_id)}"',
        ]
        if close_action:
            backdrop_attrs.append(f'data-modal-close-action="{_esc(close_action)}"')

        cls, inline = _build_classes_and_inline_style(
            f"rui-modal rui-modal-{_esc(size)}", node.type, props
        )
        modal_attrs = [f'class="{cls}"']
        if inline:
            modal_attrs.append(f'style="{inline}"')

        close_btn_action = f' data-action="{_esc(close_action)}"' if close_action else ""
        body_inner = "".join(
            render_ir_node_html(child, preset=preset) for child in node.children
        )
        return (
            f'<div {" ".join(backdrop_attrs)}>'
            f'<div {" ".join(modal_attrs)}>'
            '<div class="rui-modal-header">'
            f'<h2 id="rui-modal-title-{_esc(modal_id)}" class="rui-modal-title">{_esc(modal_title)}</h2>'
            f'<button type="button" class="rui-modal-close" aria-label="Fermer" '
            f'data-rui-modal-close="1"{close_btn_action}>&times;</button>'
            "</div>"
            f'<div class="rui-modal-body">{body_inner}</div>'
            "</div>"
            "</div>"
        )

    html_tag, base_cls = TAG_MAP.get(node.type, ("div", f"rui-{_esc(node.type)}"))
    cls, inline = _build_classes_and_inline_style(base_cls, node.type, props)
    attrs.append(f'class="{cls}"')
    if inline:
        attrs.append(f'style="{inline}"')
    if node.type == "screen" and "name" in props:
        attrs.append(f'data-screen="{_esc(props["name"])}"')

    content_parts: list[str] = []
    if text is not None:
        content_parts.append(_esc(text))
    for child in node.children:
        content_parts.append(render_ir_node_html(child, preset=preset))

    return f"<{html_tag} {' '.join(attrs)}>{''.join(content_parts)}</{html_tag}>"


def _prefix_internal_urls(css: str, base_path: str) -> str:
    """Préfixe les URLs internes `/_realui/...` et `/assets/...` dans le CSS lorsque monté sous `base_path`."""
    if not base_path:
        return css
    clean = base_path.rstrip("/")
    return (
        css.replace('url("/_realui/', f'url("{clean}/_realui/')
        .replace('url("/assets/', f'url("{clean}/assets/')
    )


def render_screen_html(
    screen_ir: UIScreenIR, *, base_path: str = ""
) -> tuple[str, str]:
    """Rend un UIScreenIR abstrait en fragment (HTML, CSS) pour le navigateur."""
    if screen_ir.root is None:
        body_html = (
            '<main class="rui-body" style="padding:2rem">'
            "<p>Aucun écran défini dans le fichier .realui.</p></main>"
        )
    else:
        preset = str(screen_ir.theme.get("preset", "real"))
        body_html = render_ir_node_html(screen_ir.root, preset=preset)

    stylesheet = build_stylesheet(screen_ir.theme, screen_ir.styles) + "\n" + RUNTIME_CSS
    stylesheet = _prefix_internal_urls(stylesheet, base_path)
    return body_html, stylesheet


def compile_screen_fragment(
    doc: Document | RealUIProject,
    screen_name: str | None = None,
    context: dict[str, Any] | None = None,
    *,
    base_path: str = "",
) -> tuple[str, str]:
    """Évalue l'AST (fichier unique ou projet modulaire) vers l'IR universel puis le rend en HTML/CSS."""
    screen_ir = evaluate_screen(doc, screen_name=screen_name, context=context)
    return render_screen_html(screen_ir, base_path=base_path)


def compile_document(
    doc: Document | RealUIProject | None,
    screen_name: str | None = None,
    page_title: str = "Real UI",
    dev_mode: bool = True,
    initial_error: RealUISyntaxError | None = None,
    context: dict[str, Any] | None = None,
    csp_nonce: str | None = None,
    base_path: str = "",
) -> str:
    """Assemble la page HTML complète incluant favicon SVG, preset, densité, base_path et mode clair/sombre."""
    clean_base = base_path.rstrip("/")
    if doc is not None and initial_error is None:
        meta = resolve_theme_meta(doc.theme)
        body_html, stylesheet = compile_screen_fragment(
            doc, screen_name=screen_name, context=context, base_path=clean_base
        )
    else:
        meta = {"preset": "real", "mode": "auto", "density": "comfortable"}
        body_html = ""
        stylesheet = _prefix_internal_urls(RUNTIME_CSS, clean_base)

    overlay_class = "" if initial_error else "rui-hidden"
    err_loc = (
        f"{_esc(initial_error.filename)} — ligne {initial_error.line}, colonne {initial_error.col}"
        if initial_error
        else ""
    )
    err_msg = _esc(initial_error.message) if initial_error else ""

    dev_badge = (
        '<div id="rui-dev-badge"><span id="rui-dev-dot" class="rui-dot"></span>'
        '<span id="rui-dev-label">Connexion...</span></div>'
        if dev_mode
        else ""
    )

    nonce_attr = f' nonce="{_esc(csp_nonce)}"' if csp_nonce else ""
    theme_init_script = (
        f"<script{nonce_attr}>"
        "try{var t=localStorage.getItem('rui-theme');"
        "if(t==='light'||t==='dark'){document.documentElement.dataset.theme=t;}}"
        "catch(e){}"
        "</script>"
    )

    return f"""<!DOCTYPE html>
<html lang="fr" data-preset="{_esc(meta['preset'])}" data-density="{_esc(meta['density'])}" data-theme="{_esc(meta['mode'])}" data-theme-mode="{_esc(meta['mode'])}">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <link rel="icon" type="image/svg+xml" href="{_esc(clean_base)}/_realui/logo.svg" />
  <title>{_esc(page_title)}</title>
  {theme_init_script}
  <style id="rui-styles">{stylesheet}</style>
</head>
<body data-base-path="{_esc(clean_base)}">
  <div id="rui-root">{body_html}</div>
  <div id="rui-toast-container"></div>
  <div id="rui-offline-banner" class="rui-offline-banner rui-hidden" role="status" aria-live="polite">
    <span class="rui-offline-dot"></span>
    <span id="rui-offline-text">Connexion interrompue — reconnexion automatique...</span>
  </div>
  {dev_badge}
  <div id="rui-error-overlay" class="{overlay_class}">
    <div class="rui-error-box">
      <span id="rui-error-tag" class="rui-error-tag">REAL UI SYNTAX ERROR</span>
      <div id="rui-error-loc" class="rui-error-loc">{err_loc}</div>
      <div id="rui-error-msg" class="rui-error-msg">{err_msg}</div>
    </div>
  </div>
  <script src="{_esc(clean_base)}/_realui/realui.js" data-dev="{str(dev_mode).lower()}"{nonce_attr}></script>
</body>
</html>"""