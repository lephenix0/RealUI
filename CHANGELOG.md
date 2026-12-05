# Changelog

All notable changes to Real UI are documented in this file.

## [1.0.0] - 2026-12-05

### Added
- **Declarative `.realui` language & pure JSON IR**: Strict indentation validator, `@for` / `@if` directives, reusable `component` / `use` blocks, and platform-agnostic `UIScreenIR` serialization (`to_dict()`).
- **Modular project layout (`ui/`)**: Automatic per-file CSS scoping (`c_<component>__*`, `s_<screen>__*`) and isolated `error_boundary` rendering when a screen or component fails.
- **Design System**: `real`, `material`, and `linear` visual presets with embedded `.woff2` fonts (`Inter`, `Roboto Flex`, `Cascadia Mono`), light/dark/auto mode, and unified branchless SVG/PNG brand icon.
- **SaaS & Form components**: `shell`, `sidebar`, `nav_item`, `table` (`columns`, `col`, `table_row`, `cell`, `table_empty`), `tabs` / `tab`, `modal`, `code` (CSP-safe copy button), and full forms (`form`, `input`, `select`/`option`, `textarea`, `checkbox`, `switch`) with grouped WebSocket submission and inline errors.
- **Python API & ASGI mounting**: `Router`, `ui.include()`, `@ui.on_connect`, `@ui.guard` / `@router.guard`, and native `root_path` prefix mounting via `ui.asgi_app()`.
- **Security & Resilience**: Strict CSP nonces (zero inline JS), anti-CSWSH WebSocket Origin check, anti-Path Traversal, sliding-window rate limiter, TTL session resumption, and offline reconnection banner.
- **CLI & Developer Experience**: `realui init` (pure frontend, zero `.py`), `realui preview`, `realui demo` (4-screen invoice showcase with live code inspector), `realui setup-editor`, `realui run`, `realui fmt`, `realui check`, and `--version`.
