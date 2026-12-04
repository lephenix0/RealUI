
from __future__ import annotations

import re
from typing import Any

SPACING_SCALE = {
    "none": "0",
    "xs": "0.25rem",
    "sm": "0.5rem",
    "md": "1rem",
    "lg": "1.5rem",
    "xl": "2rem",
}

RADIUS_SCALE = {
    "none": "0",
    "sm": "0.375rem",
    "md": "0.625rem",
    "lg": "0.875rem",
    "full": "9999px",
}

SHADOW_SCALE = {
    "none": "none",
    "sm": "0 1px 2px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.08)",
    "md": "0 4px 12px rgba(15, 23, 42, 0.08)",
    "lg": "0 12px 28px rgba(15, 23, 42, 0.12)",
}

BASE_CSS = """
*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--rui-bg);
  color: var(--rui-text);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
}
.rui-screen { min-height: 100vh; display: flex; flex-direction: column; }
.rui-header {
  display: flex;
  align-items: center;
  background: var(--rui-surface);
  border-bottom: 1px solid var(--rui-border);
}
.rui-body { flex: 1; max-width: 1080px; width: 100%; margin: 0 auto; }
.rui-card {
  background: var(--rui-surface);
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.rui-row { display: flex; flex-direction: row; align-items: center; gap: 0.75rem; }
.rui-column { display: flex; flex-direction: column; gap: 0.75rem; }
.rui-title { margin: 0; letter-spacing: -0.02em; }
.rui-text { margin: 0; }
.rui-input {
  width: 100%;
  padding: 0.625rem 0.875rem;
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: var(--rui-bg);
  color: var(--rui-text);
  font-size: 0.95rem;
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.rui-input:focus {
  border-color: var(--rui-primary);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--rui-primary) 20%, transparent);
}
.rui-label {
  display: block;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--rui-text);
  margin-bottom: -0.35rem;
}
.rui-textarea,
.rui-select {
  width: 100%;
  padding: 0.625rem 0.875rem;
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: var(--rui-bg);
  color: var(--rui-text);
  font-family: inherit;
  font-size: 0.95rem;
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.rui-textarea {
  resize: vertical;
  min-height: 5.5rem;
}
.rui-textarea:focus,
.rui-select:focus {
  border-color: var(--rui-primary);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--rui-primary) 20%, transparent);
}
.rui-checkbox {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  cursor: pointer;
  user-select: none;
  font-size: 0.925rem;
}
.rui-checkbox input[type="checkbox"] {
  width: 1.05rem;
  height: 1.05rem;
  accent-color: var(--rui-primary);
  cursor: pointer;
  margin: 0;
}
.rui-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  padding: 0.625rem 1.125rem;
  border-radius: var(--rui-radius);
  border: 1px solid transparent;
  font-weight: 600;
  font-size: 0.925rem;
  cursor: pointer;
  transition: transform 0.08s ease, opacity 0.15s ease;
}
.rui-btn:active { transform: translateY(1px); }
.rui-btn-primary { background: var(--rui-primary); color: #ffffff; }
.rui-btn-primary:hover { opacity: 0.92; }
.rui-btn-secondary {
  background: var(--rui-surface);
  color: var(--rui-text);
  border-color: var(--rui-border);
}
.rui-btn-danger { background: #dc2626; color: #ffffff; }
.rui-badge {
  display: inline-flex;
  align-items: center;
  padding: 0.2rem 0.6rem;
  border-radius: 9999px;
  font-size: 0.75rem;
  font-weight: 600;
  background: color-mix(in srgb, var(--rui-primary) 14%, transparent);
  color: var(--rui-primary);
}
.rui-btn-success { background: #16a34a; color: #ffffff; }
.rui-btn-success:hover { opacity: 0.92; }
.rui-badge-primary {
  background: color-mix(in srgb, var(--rui-primary) 15%, transparent);
  color: var(--rui-primary);
}
.rui-badge-secondary {
  background: color-mix(in srgb, var(--rui-muted) 18%, transparent);
  color: var(--rui-muted);
}
.rui-badge-success {
  background: rgba(22, 163, 74, 0.16);
  color: #16a34a;
}
.rui-badge-danger {
  background: rgba(220, 38, 38, 0.16);
  color: #ef4444;
}
.rui-icon { display: inline-block; vertical-align: middle; flex-shrink: 0; }
.rui-layout-column { display: flex; flex-direction: column; }
.rui-layout-row { display: flex; flex-direction: row; }
.rui-align-between { justify-content: space-between; align-items: center; }
.rui-align-center { justify-content: center; align-items: center; }
.rui-align-start { justify-content: flex-start; align-items: flex-start; }
.rui-align-end { justify-content: flex-end; align-items: flex-end; }
.rui-size-sm { font-size: 0.875rem; }
.rui-size-md { font-size: 1rem; }
.rui-size-lg { font-size: 1.125rem; }
.rui-size-xl { font-size: 1.5rem; }
.rui-weight-normal { font-weight: 400; }
.rui-weight-medium { font-weight: 500; }
.rui-weight-bold { font-weight: 700; }
.rui-tone-muted { color: var(--rui-muted); }
.rui-tone-primary { color: var(--rui-primary); }
.rui-tone-danger { color: #dc2626; }
"""


def _safe_css_value(value: Any) -> str:
    raw = str(value).strip()
    if re.search(r"[;{}<>]", raw):
        return ""
    return raw


def _compile_style_rules(rules: dict[str, Any]) -> str:
    declarations: list[str] = []
    for key, val in rules.items():
        if key == "padding":
            css_val = SPACING_SCALE.get(str(val), _safe_css_value(val))
            declarations.append(f"padding: {css_val};")
        elif key == "gap":
            css_val = f"{val * 0.25}rem" if isinstance(val, int) else SPACING_SCALE.get(str(val), _safe_css_value(val))
            declarations.append(f"gap: {css_val};")
        elif key == "background":
            css_val = "var(--rui-surface)" if val == "surface" else _safe_css_value(val)
            declarations.append(f"background: {css_val};")
        elif key == "border":
            if val is True:
                declarations.append("border: 1px solid var(--rui-border);")
            elif val is False:
                declarations.append("border: none;")
        elif key == "shadow":
            css_val = SHADOW_SCALE.get(str(val), _safe_css_value(val))
            declarations.append(f"box-shadow: {css_val};")
        elif key == "rounded":
            css_val = RADIUS_SCALE.get(str(val), _safe_css_value(val))
            declarations.append(f"border-radius: {css_val};")
        elif key in ("color", "width", "max-width"):
            css_val = _safe_css_value(val)
            if css_val:
                declarations.append(f"{key}: {css_val};")
    return " ".join(declarations)


def build_stylesheet(theme: dict[str, Any], styles: dict[str, dict[str, Any]]) -> str:
    primary = _safe_css_value(theme.get("primary", "#2563EB")) or "#2563EB"
    surface = _safe_css_value(theme.get("surface", "#FFFFFF")) or "#FFFFFF"
    radius = RADIUS_SCALE.get(str(theme.get("radius", "md")), "0.625rem")
    mode = str(theme.get("mode", "light"))

    theme_css = f"""
:root {{
  --rui-primary: {primary};
  --rui-surface: {surface};
  --rui-bg: #f8fafc;
  --rui-text: #0f172a;
  --rui-muted: #64748b;
  --rui-border: #e2e8f0;
  --rui-radius: {radius};
}}
"""
    if mode == "dark":
        theme_css += """
:root {
  --rui-surface: #1e293b;
  --rui-bg: #0f172a;
  --rui-text: #f8fafc;
  --rui-muted: #94a3b8;
  --rui-border: #334155;
}
"""
    elif mode == "auto":
        theme_css += """
@media (prefers-color-scheme: dark) {
  :root {
    --rui-surface: #1e293b;
    --rui-bg: #0f172a;
    --rui-text: #f8fafc;
    --rui-muted: #94a3b8;
    --rui-border: #334155;
  }
}
"""

    custom_blocks: list[str] = []
    for name, rules in styles.items():
        if re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            body = _compile_style_rules(rules)
            if body:
                custom_blocks.append(f".rui-style-{name} {{ {body} }}")

    return "\n".join([theme_css, BASE_CSS, *custom_blocks])