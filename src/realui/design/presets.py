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
.rui-tone-muted { color: var(--rui-muted); }
.rui-tone-primary { color: var(--rui-primary); }
.rui-tone-danger { color: #dc2626; }
.rui-label {
  display: block;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--rui-text);
  margin-bottom: -0.35rem;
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
.rui-textarea { resize: vertical; min-height: 5.5rem; }
.rui-input:focus-visible,
.rui-textarea:focus-visible,
.rui-select:focus-visible {
  border-color: var(--rui-primary);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--rui-primary) 22%, transparent);
}
.rui-checkbox {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  cursor: pointer;
  user-select: none;
  font-size: var(--rui-font-size);
}
.rui-checkbox input[type="checkbox"] {
  width: 1.05rem;
  height: 1.05rem;
  accent-color: var(--rui-primary);
  cursor: pointer;
  margin: 0;
}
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
"""