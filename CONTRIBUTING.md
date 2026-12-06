# Contributing to Real UI

Thank you for your interest in contributing to **Real UI**!

## Local Development Setup

```bash
git clone https://github.com/realui-dev/realui.git
cd realui
python -m venv .venv
# Linux / macOS
source .venv/bin/activate
# Windows PowerShell
.\.venv\Scripts\Activate.ps1

pip install -e .
```

Real UI intentionally keeps zero Node.js or build-step dependencies. Core runtime dependencies are strictly limited to `starlette`, `uvicorn`, `websockets`, and `watchfiles`.

## Running Tests & Style Checks

Run the full `unittest` suite before opening a pull request:

```powershell
# Windows PowerShell
$env:PYTHONPATH="src"; python -m unittest discover -s tests -v
```

```bash
# Linux / macOS
PYTHONPATH=src python -m unittest discover -s tests -v
```

Check `.realui` formatting across templates and demo screens:

```bash
realui fmt src/realui/demo_app/ui --check
realui check src/realui/demo_app/ui
```

If you edit the editor extension (`extension.js`), validate its syntax with Node.js (when available):

```bash
node --check editors/vscode-realui/extension.js
node --check src/realui/editor_extension/extension.js
```

## Architectural Rules

1. **Pure JSON IR (`src/realui/ir.py`)**: Never emit HTML tags, CSS snippets, or JS strings in the Intermediate Representation. `UIScreenIR.to_dict()` must remain pure JSON-serializable data.
2. **Strict CSP (`src/realui/compiler.py` & `src/realui/static/realui.js`)**: Never generate inline event handlers (`onclick`, `onchange`, `onsubmit`, etc.) or inline `<script>` tags outside nonce-authorized tags. All client interactions must use `data-*` attributes and delegated event listeners in `realui.js`.
3. **Editor Extension Sync**: Keep `editors/vscode-realui/` and `src/realui/editor_extension/` strictly byte-for-byte identical, and maintain `realui.tmLanguage.json` whenever new `.realui` tags are added.
4. **Zero Build Step**: `extension.js` must remain pure CommonJS (`const vscode = require("vscode")`) without `node_modules` or bundling.
5. **Comments in French**: Existing source modules and docstrings are written in French; match the surrounding style.

## Pull Request Workflow

1. Create a focused feature or bugfix branch from `main`.
2. Add or update unit tests in `tests/` covering your changes.
3. Ensure `unittest discover -s tests -v` passes 100% with zero regressions.
4. Open a pull request describing what changed and why.

## License

By contributing to Real UI, you agree that your contributions will be licensed under the **Apache License 2.0** ([LICENSE](LICENSE)).
