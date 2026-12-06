# Real UI Roadmap

This document outlines the near-term release plan for **Real UI**, focused on stability, strict backwards compatibility, and developer experience.

---

## `v1.0.0` — Release Candidate / Feature Frozen

- Core declarative `.realui` parser, strict 2-space indentation validator, and official `realui fmt` formatter.
- Pure JSON Intermediate Representation (`UIScreenIR`) cleanly decoupled from HTML/CSS rendering.
- Strict Content Security Policy (per-request CSP nonces, zero inline JS) and WebSocket anti-CSWSH origin validation.
- Built-in design presets (`linear`, `material`, `real`) with light/dark/auto themes, bundled `.woff2` fonts, and embedded SVG icons.
- Core SaaS components: `shell`, collapsible `sidebar`, `sidebar_footer`, `avatar`, `nav_item`, `table`, `tabs`, `modal`, `code`, and grouped `form` controls (`input`, `textarea`, `select`, `checkbox`, `switch`).
- Modular `ui/` project architecture, `Router` prefixes, ASGI prefix mounting (`root_path`), CLI (`init`, `preview`, `demo`, `run`, `check`, `fmt`, `setup-editor`), and VS Code / Antigravity extension (`extension.js`).

## `v1.0.1` — Stabilization & Fixes Only

*Strictly reserved for bug fixes, edge-case hardening, and documentation clarifications — **no new features**.*

- Fix edge cases reported on `.realui` parsing, HMR reload stability, and Windows/macOS/Linux terminal shortcuts.
- Address any CSS layout, accessibility contrast, or keyboard navigation regressions across built-in presets.
- Keep all `v1.0.0` public APIs, CLI flags, and `.realui` syntax 100% stable.

## `v1.1.0` — Backwards-Compatible Features

- **Parameterized components**: typed defaults and slot/children forwarding in reusable `component` blocks.
- **Enhanced `table` capabilities**: client/server column sorting and built-in pagination helpers.
- **New form & UI primitives**: `file_input`, `date_picker`, `dropdown`, `tooltip`, and `skeleton` loading states.
- **Editor distribution**: official publishing of the Real UI extension to the **VS Code Marketplace** and **Open VSX Registry**.
