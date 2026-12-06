# Real UI

**Declarative UI framework for Python backends. Write `.realui`, compile to the web — zero HTML, CSS, or JavaScript to write.**

Website: [lephenix0.github.io/RealUI](https://lephenix0.github.io/RealUI/) · Source: [github.com/lephenix0/RealUI](https://github.com/lephenix0/RealUI)

Write your interface in readable `.realui` files and your business logic in Python—zero HTML, zero CSS, and zero JavaScript to write. Real UI compiles `.realui` into a pure JSON IR and then to the web (compiled HTML/CSS plus a lightweight, CSP-hardened client runtime), with zero Node.js, zero NPM, zero build step, embedded fonts/icons, and native ASGI prefix mounting.

## Highlights

- **Zero frontend toolchain**: No Node.js, NPM, Vite, or CDN dependencies. Everything runs from a lightweight Python package (`starlette`, `uvicorn`, `websockets`, `watchfiles`).
- **Declarative `.realui` syntax**: Strict 2-space indentation, `@for` / `@if` control flow, reusable `component` / `use` blocks, and automatic per-file CSS scoping.
- **Pure JSON IR & web compilation**: Compiles `.realui` screens into a platform-agnostic `UIScreenIR` (`to_dict()`), then outputs compiled HTML/CSS paired with a lightweight, hardened client runtime.
- **SaaS-ready components**: `shell`, collapsible `sidebar`, `sidebar_footer`, `avatar`, `nav_item`, `table`, `tabs`, `modal`, `code` (with copy button), and grouped forms (`form`, `input`, `select`, `textarea`, `checkbox`, `switch`) with inline errors.
- **Built-in presets**: `linear` (default), `material`, and `real`, with light/dark/auto themes and bundled `.woff2` fonts (`Inter`, `Roboto Flex`, `Cascadia Mono`).
- **Secure by default**: Strict per-request CSP nonces (zero inline JS), XSS escaping, WebSocket Origin validation (anti-CSWSH), path traversal guards, rate limiting, and `@ui.guard` / `@router.guard`.

## Installation

```bash
pip install realui
```

## Quick Start

### 1. Launch the interactive 5-screen demo (writes nothing to disk)

```bash
realui demo
```

### 2. Scaffold a pure frontend `ui/` folder (zero `.py` files)

```bash
realui init ui
realui preview ui
```

### 3. Connect to your Python backend

```python
from realui import Session, ui

ui.load("ui", title="My App")


@ui.action
async def ping(session: Session) -> None:
    await session.notify("Connected to Python!", tone="success")


if __name__ == "__main__":
    ui.run()
```

### 4. Mount under an ASGI prefix (`/admin`)

```python
from starlette.applications import Starlette
from starlette.routing import Mount
from realui import ui

ui.load("ui", title="Admin")
app = Starlette(routes=[Mount("/admin", app=ui.asgi_app())])
```

## CLI Commands

- `realui demo [--preset linear|material|real]` — Run the built-in 5-screen invoice showcase with live `.realui` code inspector.
- `realui init [dir] [--preset ...]` — Create a modular `ui/` directory (`theme.realui`, `components/`, `screens/`, `assets/`).
- `realui preview [path]` — Live-preview `.realui` files with Hot Reload and no backend Python required.
- `realui run [main.py|ui/]` — Run an application with Python + `.realui` Hot Reload.
- `realui check [path]` — Validate syntax, indentation, and cross-file references.
- `realui fmt [path] [--check]` — Format `.realui` files to the official 2-space style.
- `realui setup-editor` — Install syntax highlighting and file icons for `.realui` files.
- `realui --version` — Print the installed version.

## Roadmap

See [ROADMAP.md](ROADMAP.md) for upcoming stabilization (`v1.0.1`) and backwards-compatible milestones (`v1.1.0`).

## License

Licensed under the [Apache License 2.0](LICENSE).
