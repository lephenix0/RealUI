from __future__ import annotations

VALID_PRESETS: set[str] = {"real", "material", "linear"}

# CSS de base commun à tous les presets (inclut tabular-nums, focus-visible et reduced-motion)
BASE_CSS = """
*, *::before, *::after { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  font-family: var(--rui-font-sans);
  font-size: var(--rui-font-size);
  background: var(--rui-bg);
  color: var(--rui-text);
  line-height: 1.5;
  -webkit-font-smoothing: antialiased;
  transition: background-color 0.18s ease, color 0.18s ease;
}
.rui-error-boundary {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  padding: 0.85rem 1rem;
  border-radius: var(--rui-radius);
  border: 1px solid rgba(239, 68, 68, 0.45);
  border-left: 4px solid #ef4444;
  background: rgba(239, 68, 68, 0.08);
  color: var(--rui-text);
  font-size: 0.875rem;
}
.rui-error-boundary-title {
  font-weight: 700;
  color: #ef4444;
  font-family: var(--rui-font-mono);
  font-size: 0.8rem;
}
.rui-error-boundary-msg {
  margin: 0;
  color: var(--rui-muted);
  white-space: pre-wrap;
}
.rui-screen { min-height: 100vh; display: flex; flex-direction: column; }
.rui-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--rui-surface);
  border-bottom: 1px solid var(--rui-border);
  padding: var(--rui-control-py) 1.25rem;
}
.rui-body {
  flex: 1;
  width: 100%;
  max-width: 960px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: var(--rui-card-gap);
}
.rui-card {
  display: flex;
  flex-direction: column;
  gap: var(--rui-card-gap);
  background: var(--rui-surface);
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
}
.rui-row { display: flex; flex-direction: row; align-items: center; gap: 0.75rem; flex-wrap: wrap; }
.rui-column { display: flex; flex-direction: column; gap: 0.75rem; }
.rui-layout-column { flex-direction: column; }
.rui-layout-row { flex-direction: row; }
.rui-align-start { justify-content: flex-start; }
.rui-align-center { justify-content: center; align-items: center; }
.rui-align-end { justify-content: flex-end; }
.rui-align-between { justify-content: space-between; }
.rui-title, .rui-text { margin: 0; }
.rui-mono {
  font-family: var(--rui-font-mono);
  font-variant-numeric: tabular-nums;
}
.rui-size-sm { font-size: 0.875rem; }
.rui-size-md { font-size: 1rem; }
.rui-size-lg { font-size: 1.25rem; }
.rui-size-xl { font-size: 1.5rem; }
.rui-weight-normal { font-weight: 400; }
.rui-weight-medium { font-weight: 500; }
.rui-weight-bold { font-weight: 700; }
.rui-tone-default { color: var(--rui-text); }
.rui-tone-muted { color: var(--rui-muted); }
.rui-tone-primary { color: var(--rui-primary); }
.rui-tone-danger { color: #dc2626; }
.rui-label {
  display: block;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--rui-text);
  margin-bottom: 0;
}
.rui-required {
  color: var(--rui-danger, #ef4444);
  margin-left: 0.2rem;
  font-weight: 600;
}
.rui-form {
  display: flex;
  flex-direction: column;
  gap: 0.9rem;
}
.rui-field {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}
.rui-input,
.rui-textarea,
.rui-select {
  width: 100%;
  padding: var(--rui-control-py) var(--rui-control-px);
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: var(--rui-bg);
  color: var(--rui-text);
  font-family: inherit;
  font-size: var(--rui-font-size);
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}
.rui-textarea { resize: vertical; min-height: 88px; font-family: inherit; }
.rui-select { cursor: pointer; }
.rui-input:disabled,
.rui-textarea:disabled,
.rui-select:disabled {
  opacity: 0.58;
  cursor: not-allowed;
}
.rui-input:focus-visible,
.rui-textarea:focus-visible,
.rui-select:focus-visible {
  border-color: var(--rui-primary);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--rui-primary) 22%, transparent);
}
.rui-field-invalid {
  border-color: var(--rui-danger) !important;
}
.rui-field-invalid:focus-visible {
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--rui-danger) 20%, transparent);
}
.rui-field-error {
  font-size: 0.78rem;
  color: var(--rui-danger);
  margin-top: -0.1rem;
}
.rui-check,
.rui-checkbox {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  cursor: pointer;
  user-select: none;
  font-size: var(--rui-font-size);
  color: var(--rui-text);
}
.rui-check-input,
.rui-checkbox input[type="checkbox"] {
  width: 1.05rem;
  height: 1.05rem;
  accent-color: var(--rui-primary);
  cursor: pointer;
  margin: 0;
}
.rui-check-label { line-height: 1.35; }
.rui-switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 0.65rem;
  cursor: pointer;
  user-select: none;
  font-size: var(--rui-font-size);
  color: var(--rui-text);
}
.rui-switch-input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
  margin: 0;
}
.rui-switch-track {
  position: relative;
  display: inline-flex;
  align-items: center;
  width: 36px;
  height: 20px;
  flex-shrink: 0;
  border-radius: 9999px;
  background: color-mix(in srgb, var(--rui-muted) 32%, transparent);
  border: 1px solid var(--rui-border);
  transition: background-color 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}
.rui-switch-thumb {
  width: 14px;
  height: 14px;
  border-radius: 9999px;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.25);
  transform: translateX(2px);
  transition: transform 0.16s ease;
}
.rui-switch-input:checked + .rui-switch-track {
  background: var(--rui-primary);
  border-color: var(--rui-primary);
}
.rui-switch-input:checked + .rui-switch-track .rui-switch-thumb {
  transform: translateX(18px);
}
.rui-switch-input:focus-visible + .rui-switch-track {
  outline: 2px solid var(--rui-primary);
  outline-offset: 2px;
}
.rui-switch-input:disabled + .rui-switch-track {
  opacity: 0.55;
  cursor: not-allowed;
}
.rui-switch-input:disabled ~ .rui-switch-label {
  opacity: 0.6;
  cursor: not-allowed;
}
.rui-switch-label { line-height: 1.35; }
.rui-btn {
  position: relative;
  overflow: hidden;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  padding: var(--rui-control-py) var(--rui-control-px);
  border: 1px solid transparent;
  border-radius: var(--rui-radius);
  font-family: inherit;
  font-size: var(--rui-font-size);
  font-weight: 500;
  cursor: pointer;
  user-select: none;
  transition: opacity 0.15s ease, transform 0.08s ease, box-shadow 0.15s ease, background-color 0.15s ease;
}
.rui-btn:active { transform: scale(0.98); }
.rui-btn:disabled { opacity: 0.55; cursor: not-allowed; transform: none; }
.rui-btn:focus-visible {
  outline: 2px solid var(--rui-primary);
  outline-offset: 2px;
}
.rui-btn-primary { background: var(--rui-primary); color: #ffffff; }
.rui-btn-primary:hover { opacity: 0.92; }
.rui-btn-secondary {
  background: transparent;
  color: var(--rui-text);
  border-color: var(--rui-border);
}
.rui-btn-secondary:hover {
  background: color-mix(in srgb, var(--rui-text) 6%, transparent);
}
.rui-btn-success { background: #16a34a; color: #ffffff; }
.rui-btn-success:hover { opacity: 0.92; }
.rui-btn-danger { background: #dc2626; color: #ffffff; }
.rui-btn-danger:hover { opacity: 0.92; }
.rui-btn-ghost {
  background: transparent;
  color: var(--rui-muted);
  border-color: transparent;
}
.rui-btn-ghost:hover {
  background: color-mix(in srgb, var(--rui-text) 6%, transparent);
  color: var(--rui-text);
}
.rui-btn.rui-size-sm {
  padding: 0.28rem 0.62rem;
  font-size: 0.78rem;
  gap: 0.35rem;
}
.rui-badge {
  display: inline-flex;
  align-items: center;
  padding: 0.22rem 0.65rem;
  border-radius: 9999px;
  font-size: 0.8rem;
  font-weight: 600;
  font-family: var(--rui-font-mono);
  font-variant-numeric: tabular-nums;
  background: color-mix(in srgb, var(--rui-primary) 15%, transparent);
  color: var(--rui-primary);
}
.rui-badge-primary {
  background: color-mix(in srgb, var(--rui-primary) 15%, transparent);
  color: var(--rui-primary);
}
.rui-badge-secondary {
  background: color-mix(in srgb, var(--rui-muted) 18%, transparent);
  color: var(--rui-muted);
}
.rui-badge-success { background: rgba(22, 163, 74, 0.16); color: #16a34a; }
.rui-badge-danger { background: rgba(220, 38, 38, 0.16); color: #ef4444; }
.rui-icon { display: inline-block; flex-shrink: 0; }
/* Coque applicative (`shell`) et barre latérale (`sidebar` / `nav_item`) */
.rui-shell {
  min-height: 100vh;
  display: flex;
  flex-direction: row;
  align-items: stretch;
  position: relative;
}
.rui-main,
.rui-shell-main,
.rui-shell > :not(.rui-sidebar):not(.rui-sidebar-backdrop):not(.rui-sidebar-toggle) {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}
@media (min-width: 768px) {
  .rui-shell {
    height: 100vh;
    overflow: hidden;
  }
  .rui-sidebar {
    height: 100vh;
    overflow-y: auto;
    overflow-x: hidden;
    scrollbar-width: thin;
  }
  .rui-main,
  .rui-shell-main,
  .rui-shell > :not(.rui-sidebar):not(.rui-sidebar-backdrop):not(.rui-sidebar-toggle) {
    height: 100vh;
    overflow-y: auto;
  }
}
.rui-kpi-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1rem;
  width: 100%;
}
.rui-kpi-grid > * {
  min-width: 0;
}
.rui-sidebar {
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  background: var(--rui-surface);
  border-right: 1px solid var(--rui-border);
  padding: 1rem 0.75rem;
  transition: width 0.2s ease, padding 0.2s ease;
}
.rui-sidebar-sm { width: 200px; }
.rui-sidebar-md { width: 248px; }
.rui-sidebar-lg { width: 296px; }
.rui-sidebar-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.25rem 0.5rem 0.65rem;
  border-bottom: 1px solid var(--rui-border);
}
.rui-sidebar-brand {
  display: flex;
  flex-direction: column;
  gap: 0.1rem;
  min-width: 0;
}
.rui-sidebar-actions {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  flex-shrink: 0;
}
.rui-sidebar-title {
  font-size: 0.95rem;
  font-weight: 700;
  color: var(--rui-text);
  letter-spacing: -0.015em;
}
.rui-sidebar-subtitle {
  font-size: 0.75rem;
  color: var(--rui-muted);
}
.rui-sidebar-nav {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.rui-sidebar-footer {
  margin-top: auto;
  padding-top: 0.7rem;
  border-top: 1px solid var(--rui-border);
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
.rui-sidebar-footer .rui-avatar-block {
  margin-top: 0.45rem;
  padding: 0.65rem 0.5rem 0.15rem;
  border-top: 1px solid var(--rui-border);
}
.rui-avatar-block,
.rui-avatar-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  min-width: 0;
}
.rui-collapsed-only,
.rui-shell:not(.is-sidebar-collapsed) .rui-collapsed-only {
  display: none !important;
}
.rui-shell.is-sidebar-collapsed .rui-collapsed-only {
  display: inline-flex !important;
}
.rui-avatar-btn {
  padding: 0.2rem 0.35rem 0.2rem 0.2rem;
  border: 1px solid var(--rui-border);
  border-radius: 9999px;
  background: var(--rui-surface);
  color: var(--rui-text);
  font-family: inherit;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.rui-avatar-btn:hover {
  background: color-mix(in srgb, var(--rui-text) 5%, var(--rui-surface));
}
.rui-avatar-circle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  border-radius: 9999px;
  font-weight: 700;
  font-size: 0.75rem;
  letter-spacing: 0.02em;
  background: color-mix(in srgb, var(--rui-primary) 16%, transparent);
  color: var(--rui-primary);
  border: 1px solid color-mix(in srgb, var(--rui-primary) 32%, transparent);
}
.rui-avatar-sm { width: 30px; height: 30px; font-size: 0.72rem; }
.rui-avatar-md { width: 36px; height: 36px; font-size: 0.8rem; }
.rui-avatar-lg { width: 44px; height: 44px; font-size: 0.92rem; }
.rui-avatar-meta {
  display: flex;
  flex-direction: column;
  min-width: 0;
  text-align: left;
  line-height: 1.25;
}
.rui-avatar-name {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--rui-text);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rui-avatar-role {
  font-size: 0.72rem;
  color: var(--rui-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.rui-nav-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.52rem 0.7rem;
  border: 1px solid transparent;
  border-radius: var(--rui-radius);
  background: transparent;
  color: var(--rui-muted);
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.rui-nav-item:hover {
  background: color-mix(in srgb, var(--rui-text) 5%, transparent);
  color: var(--rui-text);
}
.rui-nav-item.is-active {
  background: color-mix(in srgb, var(--rui-primary) 12%, transparent);
  color: var(--rui-primary);
  font-weight: 600;
}
.rui-nav-label { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rui-nav-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.rui-nav-item-toggle .rui-nav-icon-unchecked { color: #f59e0b; }
.rui-nav-item-toggle .rui-nav-icon-checked { display: none; }
.rui-nav-item-toggle.is-checked .rui-nav-icon-unchecked { display: none; }
.rui-nav-item-toggle.is-checked .rui-nav-icon-checked {
  display: inline-flex;
  color: var(--rui-primary);
}
.rui-nav-switch {
  display: inline-flex;
  align-items: center;
  flex-shrink: 0;
  margin-left: auto;
}
.rui-nav-item-toggle.is-checked .rui-switch-track {
  background: var(--rui-primary);
  border-color: var(--rui-primary);
}
.rui-nav-item-toggle.is-checked .rui-switch-thumb {
  transform: translateX(18px);
}
.rui-nav-badge {
  display: inline-flex;
  align-items: center;
  padding: 0.1rem 0.45rem;
  border-radius: 9999px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: var(--rui-font-mono);
  font-variant-numeric: tabular-nums;
  background: color-mix(in srgb, var(--rui-text) 8%, transparent);
  color: var(--rui-text);
}
.rui-sidebar-toggle,
.rui-sidebar-close,
.rui-sidebar-backdrop { display: none; }
.rui-sidebar-toggle,
.rui-sidebar-close {
  align-items: center;
  justify-content: center;
  padding: 0.4rem;
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: var(--rui-surface);
  color: var(--rui-text);
  cursor: pointer;
}
.rui-sidebar-header .rui-sidebar-toggle[data-rui-toggle-sidebar="1"] {
  display: inline-flex;
  width: 1.85rem;
  height: 1.85rem;
  padding: 0;
  background: transparent;
  color: var(--rui-muted);
}
.rui-sidebar-header .rui-sidebar-toggle[data-rui-toggle-sidebar="1"]:hover {
  background: color-mix(in srgb, var(--rui-text) 6%, transparent);
  color: var(--rui-text);
}
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] {
  width: 64px;
  padding: 0.9rem 0.5rem;
}
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-sidebar-header {
  justify-content: center;
  padding-inline: 0;
}
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-sidebar-brand,
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-nav-label,
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-nav-badge,
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-nav-switch,
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-sidebar-footer .rui-avatar-block {
  display: none;
}
.rui-shell.is-sidebar-collapsed .rui-sidebar[data-collapsible="true"] .rui-nav-item {
  justify-content: center;
  padding-inline: 0.5rem;
}
@media (max-width: 767px) {
  .rui-kpi-grid {
    grid-template-columns: 1fr;
  }
  .rui-sidebar-toggle {
    display: inline-flex;
    position: fixed;
    top: 0.65rem;
    left: 0.75rem;
    z-index: 9001;
  }
  .rui-sidebar-header .rui-sidebar-toggle[data-rui-toggle-sidebar="1"] {
    display: none;
  }
  .rui-sidebar {
    position: fixed;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 9002;
    transform: translateX(-105%);
    transition: transform 0.2s ease;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.22);
  }
  .rui-sidebar.is-open { transform: translateX(0); }
  .rui-sidebar-close { display: inline-flex; }
  .rui-sidebar-backdrop {
    position: fixed;
    inset: 0;
    background: rgba(2, 6, 23, 0.45);
    z-index: 9000;
  }
  .rui-sidebar-backdrop.is-open { display: block; }
}

/* Tableau de données (`table`, `columns`, `col`, `table_row`, `cell`, `table_empty`) */
.rui-table-wrap {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: var(--rui-surface);
}
.rui-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
  font-size: 0.875rem;
}
.rui-th {
  padding: 0.65rem 0.9rem;
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--rui-muted);
  border-bottom: 1px solid var(--rui-border);
  background: color-mix(in srgb, var(--rui-text) 2.5%, var(--rui-surface));
  white-space: nowrap;
}
.rui-td {
  padding: 0.72rem 0.9rem;
  border-bottom: 1px solid var(--rui-border);
  color: var(--rui-text);
  vertical-align: middle;
}
.rui-table tbody tr:last-child .rui-td { border-bottom: none; }
.rui-table-compact .rui-th { padding: 0.45rem 0.7rem; }
.rui-table-compact .rui-td { padding: 0.45rem 0.7rem; font-size: 0.825rem; }
.rui-table-striped tbody tr:nth-child(even) {
  background: color-mix(in srgb, var(--rui-text) 2.2%, transparent);
}
.rui-table-hover tbody tr:hover {
  background: color-mix(in srgb, var(--rui-primary) 4.5%, transparent);
}
.rui-tr.is-active {
  background: color-mix(in srgb, var(--rui-primary) 8%, transparent);
}
.rui-tr-clickable { cursor: pointer; }
.rui-table-empty {
  padding: 2rem 1rem;
  text-align: center;
  color: var(--rui-muted);
  font-size: 0.875rem;
}
.rui-th.rui-align-left, .rui-td.rui-align-left { text-align: left; }
.rui-th.rui-align-center, .rui-td.rui-align-center { text-align: center; }
.rui-th.rui-align-right, .rui-td.rui-align-right { text-align: right; }
.rui-col-auto { width: auto; }
.rui-col-sm { width: 110px; }
.rui-col-md { width: 180px; }
.rui-col-lg { width: 260px; }

/* Onglets (`tabs` / `tab`) */
.rui-tabs { display: flex; flex-direction: column; gap: 1rem; }
.rui-tablist {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 0.35rem;
  overflow-x: auto;
  overflow-y: hidden;
  scrollbar-width: none;
  -ms-overflow-style: none;
}
.rui-tablist::-webkit-scrollbar { display: none; }
.rui-tabs-underline .rui-tablist {
  border-bottom: 1px solid var(--rui-border);
  gap: 1.15rem;
}
.rui-tab-trigger {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.55rem 0.15rem 0.65rem;
  border: none;
  background: transparent;
  color: var(--rui-muted);
  font-family: inherit;
  font-size: 0.875rem;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: color 0.15s ease, background-color 0.15s ease;
}
.rui-tab-trigger:hover { color: var(--rui-text); }
.rui-tabs-underline .rui-tab-trigger.is-active {
  color: var(--rui-text);
  font-weight: 600;
}
.rui-tabs-underline .rui-tab-trigger.is-active::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  height: 2px;
  background: var(--rui-primary);
  border-radius: 2px 2px 0 0;
}
.rui-tabs-pills .rui-tablist {
  padding: 0.25rem;
  background: color-mix(in srgb, var(--rui-text) 4%, var(--rui-surface));
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  width: fit-content;
}
.rui-tabs-pills .rui-tab-trigger {
  padding: 0.38rem 0.75rem;
  border-radius: calc(var(--rui-radius) - 2px);
}
.rui-tabs-pills .rui-tab-trigger.is-active {
  background: var(--rui-surface);
  color: var(--rui-text);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.08);
}
.rui-tab-badge {
  display: inline-flex;
  align-items: center;
  padding: 0.08rem 0.42rem;
  border-radius: 9999px;
  font-size: 0.72rem;
  font-weight: 600;
  font-family: var(--rui-font-mono);
  font-variant-numeric: tabular-nums;
  background: color-mix(in srgb, var(--rui-primary) 14%, transparent);
  color: var(--rui-primary);
}
.rui-tab-panel { display: flex; flex-direction: column; gap: 0.85rem; }

/* Modale (`modal`) */
.rui-modal-backdrop {
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.25rem;
  background: rgba(2, 6, 23, 0.58);
  backdrop-filter: blur(4px);
  z-index: 9500;
}
.rui-modal {
  width: 100%;
  max-height: calc(100vh - 2.5rem);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  background: var(--rui-surface);
  color: var(--rui-text);
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  box-shadow: 0 20px 50px rgba(0, 0, 0, 0.28);
  animation: ruiModalIn 0.16s ease-out;
}
.rui-modal-sm { max-width: 420px; }
.rui-modal-md { max-width: 560px; }
.rui-modal-lg { max-width: 760px; }
.rui-modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.95rem 1.15rem;
  border-bottom: 1px solid var(--rui-border);
}
.rui-modal-title {
  margin: 0;
  font-size: 1rem;
  font-weight: 600;
  color: var(--rui-text);
}
.rui-modal-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.85rem;
  height: 1.85rem;
  border: 1px solid transparent;
  border-radius: var(--rui-radius);
  background: transparent;
  color: var(--rui-muted);
  font-size: 1.25rem;
  line-height: 1;
  cursor: pointer;
  transition: background-color 0.15s ease, color 0.15s ease;
}
.rui-modal-close:hover {
  background: color-mix(in srgb, var(--rui-text) 7%, transparent);
  color: var(--rui-text);
}
.rui-modal-body {
  display: flex;
  flex-direction: column;
  gap: 0.95rem;
  padding: 1.1rem 1.15rem 1.2rem;
}
@keyframes ruiModalIn {
  from { opacity: 0; transform: translateY(6px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
/* Bloc d'affichage de code source (`code`) */
.rui-code-block {
  border: 1px solid var(--rui-border);
  border-radius: var(--rui-radius);
  background: color-mix(in srgb, var(--rui-bg) 68%, var(--rui-surface));
  overflow: hidden;
}
.rui-code-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.45rem 0.85rem;
  border-bottom: 1px solid var(--rui-border);
  background: color-mix(in srgb, var(--rui-text) 3%, var(--rui-surface));
}
.rui-code-title {
  font-family: var(--rui-font-mono);
  font-size: 0.75rem;
  font-weight: 600;
  color: var(--rui-muted);
}
.rui-code-copy {
  padding: 0.22rem 0.6rem;
  border: 1px solid var(--rui-border);
  border-radius: calc(var(--rui-radius) - 2px);
  background: var(--rui-surface);
  color: var(--rui-text);
  font-family: inherit;
  font-size: 0.75rem;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.rui-code-copy:hover {
  background: color-mix(in srgb, var(--rui-text) 6%, var(--rui-surface));
}
.rui-code-copy.is-copied {
  border-color: var(--rui-primary);
  color: var(--rui-primary);
}
.rui-code-pre {
  margin: 0;
  padding: 0.85rem 1rem;
  overflow-x: auto;
  font-family: var(--rui-font-mono);
  font-size: 0.8rem;
  line-height: 1.55;
  color: var(--rui-text);
}
.rui-code-pre code {
  font-family: inherit;
  white-space: pre;
}
.rui-offline-banner {
  position: fixed;
  bottom: 1rem;
  left: 50%;
  transform: translateX(-50%);
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  padding: 0.55rem 1rem;
  border-radius: 9999px;
  background: rgba(15, 23, 42, 0.94);
  color: #f8fafc;
  border: 1px solid rgba(245, 158, 11, 0.45);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
  font-size: 0.85rem;
  font-weight: 500;
  z-index: 9998;
}
.rui-offline-dot {
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: #f59e0b;
  animation: ruiPulse 1.2s ease-in-out infinite;
}
@keyframes ruiPulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.35; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
"""

# Preset Material Design 3 — 100 % embarqué (boutons pilules, tonal containers, Ripple)
MATERIAL_CSS = """
html[data-preset="material"] {
  --rui-md-surface-container: color-mix(in srgb, var(--rui-primary) 5%, var(--rui-surface));
  --rui-md-tonal-bg: color-mix(in srgb, var(--rui-primary) 14%, var(--rui-surface));
  --rui-md-tonal-hover: color-mix(in srgb, var(--rui-primary) 22%, var(--rui-surface));
}
html[data-preset="material"] .rui-header {
  background: var(--rui-md-surface-container);
  border-bottom: none;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
}
html[data-preset="material"] .rui-card {
  background: var(--rui-md-surface-container);
  border: 1px solid color-mix(in srgb, var(--rui-border) 60%, transparent);
  border-radius: 16px;
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08), 0 1px 2px rgba(0, 0, 0, 0.06);
}
html[data-preset="material"] .rui-btn {
  border-radius: 9999px;
  padding-inline: calc(var(--rui-control-px) + 0.35rem);
  font-weight: 600;
  letter-spacing: 0.01em;
}
html[data-preset="material"] .rui-btn-primary {
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.20);
}
html[data-preset="material"] .rui-btn-primary:hover {
  opacity: 1;
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.24);
  filter: brightness(1.05);
}
html[data-preset="material"] .rui-btn-secondary {
  background: var(--rui-md-tonal-bg);
  color: var(--rui-text);
  border-color: transparent;
}
html[data-preset="material"] .rui-btn-secondary:hover {
  background: var(--rui-md-tonal-hover);
}
html[data-preset="material"] .rui-input,
html[data-preset="material"] .rui-textarea,
html[data-preset="material"] .rui-select {
  border-radius: 10px;
  border-width: 1.5px;
  background: var(--rui-surface);
}
html[data-preset="material"] .rui-input:focus-visible,
html[data-preset="material"] .rui-textarea:focus-visible,
html[data-preset="material"] .rui-select:focus-visible {
  border-color: var(--rui-primary);
  box-shadow: inset 0 0 0 1px var(--rui-primary);
}
html[data-preset="material"] .rui-badge {
  border-radius: 8px;
}
.rui-ripple {
  position: absolute;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.22;
  transform: scale(0);
  pointer-events: none;
  animation: ruiRipple 0.5s ease-out forwards;
}
@keyframes ruiRipple {
  to {
    transform: scale(2.4);
    opacity: 0;
  }
}
"""

# Preset Linear — esthétique SaaS haute précision (surfaces subtiles, bordures fines, zéro lourdeur)
LINEAR_CSS = """
html[data-preset="linear"] {
  --rui-bg: #fafafa;
  --rui-surface: #ffffff;
  --rui-text: #111318;
  --rui-muted: #667085;
  --rui-border: rgba(15, 23, 42, 0.09);
  --rui-radius: 8px;
}
html[data-preset="linear"][data-theme="dark"] {
  --rui-bg: #0b0d11;
  --rui-surface: #13161d;
  --rui-text: #f1f5f9;
  --rui-muted: #8b95a7;
  --rui-border: rgba(255, 255, 255, 0.08);
}
@media (prefers-color-scheme: dark) {
  html[data-preset="linear"][data-theme="auto"] {
    --rui-bg: #0b0d11;
    --rui-surface: #13161d;
    --rui-text: #f1f5f9;
    --rui-muted: #8b95a7;
    --rui-border: rgba(255, 255, 255, 0.08);
  }
}
html[data-preset="linear"] .rui-title {
  letter-spacing: -0.025em;
  font-weight: 600;
}
html[data-preset="linear"] .rui-header {
  background: color-mix(in srgb, var(--rui-surface) 82%, transparent);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--rui-border);
  box-shadow: none !important;
}
html[data-preset="linear"] .rui-card {
  background: var(--rui-surface);
  border: 1px solid var(--rui-border);
  border-radius: 10px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
}
html[data-preset="linear"] .rui-btn {
  border-radius: 7px;
  font-weight: 500;
  letter-spacing: -0.01em;
  padding: 0.48rem 0.85rem;
}
html[data-preset="linear"] .rui-btn.rui-size-sm {
  padding: 0.26rem 0.58rem;
  font-size: 0.78rem;
  border-radius: 6px;
}
html[data-preset="linear"] .rui-btn-primary {
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.22), 0 1px 2px rgba(0, 0, 0, 0.16);
}
html[data-preset="linear"] .rui-btn-secondary {
  background: color-mix(in srgb, var(--rui-text) 3%, var(--rui-surface));
  border: 1px solid var(--rui-border);
}
html[data-preset="linear"] .rui-btn-secondary:hover {
  background: color-mix(in srgb, var(--rui-text) 7%, var(--rui-surface));
}
html[data-preset="linear"] .rui-btn-danger {
  background: color-mix(in srgb, var(--rui-danger) 8%, transparent);
  color: var(--rui-danger);
  border: 1px solid color-mix(in srgb, var(--rui-danger) 35%, transparent);
}
html[data-preset="linear"] .rui-btn-danger:hover {
  opacity: 1;
  background: var(--rui-danger);
  color: #ffffff;
  border-color: var(--rui-danger);
}
html[data-preset="linear"] .rui-input,
html[data-preset="linear"] .rui-textarea,
html[data-preset="linear"] .rui-select {
  border-radius: 7px;
  background: color-mix(in srgb, var(--rui-bg) 60%, var(--rui-surface));
  border: 1px solid var(--rui-border);
}
html[data-preset="linear"] .rui-badge {
  border-radius: 6px;
  border: 1px solid color-mix(in srgb, var(--rui-primary) 28%, transparent);
  font-weight: 500;
}
/* Finitions Linear pour les 4 composants SaaS structurants */
html[data-preset="linear"] .rui-sidebar {
  background: color-mix(in srgb, var(--rui-bg) 55%, var(--rui-surface));
  border-right: 1px solid var(--rui-border);
}
html[data-preset="linear"] .rui-nav-item {
  border-radius: 7px;
  padding: 0.46rem 0.65rem;
}
html[data-preset="linear"] .rui-nav-item.is-active {
  background: color-mix(in srgb, var(--rui-text) 6.5%, transparent);
  color: var(--rui-text);
  border-color: var(--rui-border);
}
html[data-preset="linear"] .rui-table-wrap {
  border-radius: 10px;
  border: 1px solid var(--rui-border);
  box-shadow: none;
}
html[data-preset="linear"] .rui-th {
  background: color-mix(in srgb, var(--rui-bg) 70%, var(--rui-surface));
  font-size: 0.72rem;
}
html[data-preset="linear"] .rui-tabs-underline .rui-tab-trigger.is-active::after {
  height: 2px;
}
html[data-preset="linear"] .rui-modal {
  border-radius: 10px;
  border: 1px solid var(--rui-border);
  box-shadow: 0 24px 48px rgba(0, 0, 0, 0.22);
}
html[data-preset="linear"] .rui-switch-track {
  border: 1px solid var(--rui-border);
}
html[data-preset="linear"] .rui-field-invalid {
  border-color: var(--rui-danger) !important;
}
html[data-preset="linear"] .rui-code-block {
  border: 1px solid var(--rui-border);
  border-radius: 9px;
}
html[data-preset="linear"] .rui-code-copy {
  border-radius: 6px;
}
"""