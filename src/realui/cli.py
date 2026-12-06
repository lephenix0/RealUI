from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from realui import __version__
from realui.demo import create_demo_app
from realui.design import VALID_PRESETS
from realui.formatter import format_file
from realui.logger import log_error, log_info, log_warn
from realui.parser import RealUISyntaxError
from realui.preview import create_preview_app
from realui.project import load_project
from realui.reloader import run_with_python_reloader
from realui.scaffolding import init_project, setup_editor


def _collect_realui_files(target: Path) -> list[Path]:
    """Récupère un fichier `.realui` ou tous les fichiers `.realui` d'un dossier."""
    if target.is_file():
        return [target]
    return sorted(target.rglob("*.realui"))


def _build_parser() -> argparse.ArgumentParser:
    """Construit l'analyseur d'arguments officiel de la CLI Real UI."""
    parser = argparse.ArgumentParser(prog="realui", description="Real UI CLI")
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"realui {__version__}",
        help="Affiche la version installée de Real UI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Commande : realui init [dossier]
    init_cmd = subparsers.add_parser(
        "init",
        help="Crée un dossier frontend modulaire (.realui) sans aucun fichier Python",
    )
    init_cmd.add_argument(
        "target",
        nargs="?",
        default="ui",
        help="Dossier frontend à générer (par défaut : ui)",
    )
    init_cmd.add_argument(
        "--preset",
        choices=sorted(VALID_PRESETS),
        default="linear",
        help="Preset visuel initial (défaut : linear)",
    )
    init_cmd.add_argument(
        "--force",
        action="store_true",
        help="Écrase le dossier cible s'il existe déjà et n'est pas vide",
    )

    # 2. Commande : realui preview [chemin]
    preview_cmd = subparsers.add_parser(
        "preview",
        help="Prévisualise un dossier ui/ ou un fichier .realui sans backend Python",
    )
    preview_cmd.add_argument(
        "path",
        nargs="?",
        default="ui",
        help="Dossier modulaire ui/ ou fichier .realui à prévisualiser (défaut : ui)",
    )
    preview_cmd.add_argument("--host", default="127.0.0.1")
    preview_cmd.add_argument("--port", type=int, default=8000)
    preview_cmd.add_argument(
        "--no-browser", action="store_true", help="N'ouvre pas le navigateur"
    )
    preview_cmd.add_argument(
        "--no-reload", action="store_true", help="Désactive le Hot Reload"
    )

    # 3. Commande : realui demo
    demo_cmd = subparsers.add_parser(
        "demo",
        help="Lance la vitrine SaaS embarquée sans créer aucun fichier sur le disque",
    )
    demo_cmd.add_argument("--host", default="127.0.0.1")
    demo_cmd.add_argument("--port", type=int, default=8000)
    demo_cmd.add_argument(
        "--no-browser", action="store_true", help="N'ouvre pas le navigateur"
    )
    demo_cmd.add_argument(
        "--preset",
        choices=sorted(VALID_PRESETS),
        default=None,
        help="Preset visuel à appliquer au démarrage (real, material, linear)",
    )

    # 4. Commande : realui setup-editor
    editor_cmd = subparsers.add_parser(
        "setup-editor",
        help="Installe automatiquement la coloration syntaxique et l'icône .realui dans votre éditeur",
    )
    editor_cmd.add_argument(
        "--editor",
        choices=("auto", "vscode", "antigravity", "all"),
        default="auto",
        help="Éditeur cible (défaut : auto)",
    )

    # 5. Commande : realui run
    run_cmd = subparsers.add_parser(
        "run", help="Lance une application .py, .realui ou un dossier ui/"
    )
    run_cmd.add_argument(
        "target",
        nargs="?",
        default="main.py",
        help="Fichier Python (main.py), interface (.realui) ou dossier modulaire (ui/) à lancer",
    )
    run_cmd.add_argument("--host", default="127.0.0.1")
    run_cmd.add_argument("--port", type=int, default=8000)
    run_cmd.add_argument(
        "--prod", action="store_true", help="Mode production (sans Hot Reload)"
    )
    run_cmd.add_argument(
        "--no-browser", action="store_true", help="N'ouvre pas le navigateur"
    )

    # 6. Commande : realui fmt
    fmt_cmd = subparsers.add_parser(
        "fmt", help="Formate automatiquement les fichiers .realui"
    )
    fmt_cmd.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Fichier .realui ou dossier à formater (par défaut : dossier courant)",
    )
    fmt_cmd.add_argument(
        "--check",
        action="store_true",
        help="Vérifie le formatage sans modifier les fichiers (utile en CI)",
    )

    # 7. Commande : realui check
    check_cmd = subparsers.add_parser(
        "check",
        help="Valide la syntaxe et les références croisées d'un fichier .realui ou dossier ui/",
    )
    check_cmd.add_argument(
        "target",
        nargs="?",
        default="ui",
        help="Fichier .realui ou dossier modulaire à vérifier (défaut : ui)",
    )

    return parser


def _cmd_init(args: argparse.Namespace) -> None:
    """Exécute `realui init` et affiche les commandes suivantes dans le terminal."""
    try:
        created = init_project(args.target, preset=args.preset, force=args.force)
    except (ValueError, FileExistsError) as err:
        log_error(str(err))
        sys.exit(1)

    target_label = args.target
    log_info(f"Projet frontend Real UI initialisé dans '{target_label}/' (preset: {args.preset})")
    for path in created:
        print(f"  + {path}")
    print("\nÉtapes suivantes :")
    print(f"  1. Prévisualiser sans backend : realui preview {target_label}")
    print("  2. Brancher plus tard à votre backend Python :")
    print("       from realui import ui")
    print(f'       ui.load("{target_label}")')
    print("       ui.run()")


def _cmd_preview(args: argparse.Namespace) -> None:
    """Exécute `realui preview` sans exiger de fichier Python backend."""
    target = Path(args.path).resolve()
    if not target.exists():
        log_error(f"Chemin introuvable pour l'aperçu : {target}")
        log_info("Lancez d'abord `realui init` pour créer `ui/`, ou essayez `realui demo`.")
        sys.exit(1)

    os.environ["REALUI_HOST"] = args.host
    os.environ["REALUI_PORT"] = str(args.port)
    app = create_preview_app(target)
    app.run(
        host=args.host,
        port=args.port,
        reload=not args.no_reload,
        open_browser=not args.no_browser,
    )


def _cmd_demo(args: argparse.Namespace) -> None:
    """Exécute `realui demo` depuis les ressources embarquées du package."""
    os.environ["REALUI_HOST"] = args.host
    os.environ["REALUI_PORT"] = str(args.port)
    app = create_demo_app(preset=args.preset)
    app.run(
        host=args.host,
        port=args.port,
        reload=False,
        open_browser=not args.no_browser,
    )


def _cmd_setup_editor(args: argparse.Namespace) -> None:
    """Installe l'extension de coloration syntaxique `.realui` dans les éditeurs détectés."""
    installed = setup_editor(editor=args.editor)
    if not installed:
        log_warn("Aucun répertoire d'éditeur détecté automatiquement.")
        log_info(
            "Dossiers attendus : ~/.vscode ou ~/.antigravity "
            "(utilisez `--editor vscode`, `--editor antigravity` ou `--editor all` pour forcer)."
        )
        return

    for editor_name, dest_dir in installed:
        log_info(f"Extension Real UI installée pour {editor_name} : {dest_dir}")
    print("Rechargez la fenêtre de votre éditeur (`Developer: Reload Window`) pour activer la coloration.")


def _cmd_fmt(args: argparse.Namespace) -> None:
    """Exécute `realui fmt` sur un fichier `.realui` ou un dossier complet."""
    target = Path(args.target).resolve()
    if not target.exists():
        log_error(f"Chemin introuvable : {target}")
        sys.exit(1)

    files = _collect_realui_files(target)
    if not files:
        log_warn("Aucun fichier .realui trouvé.")
        return

    changed_files: list[Path] = []
    for file_path in files:
        if format_file(file_path, check_only=args.check):
            changed_files.append(file_path)

    if args.check:
        if changed_files:
            for path in changed_files:
                log_warn(f"Non formaté : {path.name}")
            sys.exit(1)
        log_info(f"{len(files)} fichier(s) .realui déjà conformes.")
        return

    if changed_files:
        for path in changed_files:
            log_info(f"Formaté : {path.name}")
    else:
        log_info(f"{len(files)} fichier(s) .realui déjà propres.")


def _cmd_check(args: argparse.Namespace) -> None:
    """Valide un fichier `.realui` ou un dossier modulaire `ui/` et rapporte toute erreur."""
    target = Path(args.target).resolve()
    if not target.exists():
        log_error(f"Chemin introuvable : {target}")
        sys.exit(1)

    try:
        project = load_project(target)
    except RealUISyntaxError as err:
        log_error(f"{err.filename}:{err.line}:{err.col} — {err.message}")
        sys.exit(1)

    errors = [
        *project.global_errors,
        *project.component_errors.values(),
        *project.screen_errors.values(),
    ]
    if errors:
        for err in errors:
            log_error(f"{err.filename}:{err.line}:{err.col} — {err.message}")
        sys.exit(1)

    log_info(
        f"Validation réussie : {len(project.screens)} écran(s), "
        f"{len(project.components)} composant(s)."
    )


def _cmd_run(args: argparse.Namespace) -> None:
    """Exécute `realui run` sur un script `.py` ou bascule en preview sur `.realui` / dossier."""
    target = Path(args.target).resolve()
    if not target.exists():
        log_error(f"Fichier introuvable : {target}")
        sys.exit(1)

    url = f"http://{args.host}:{args.port}"
    os.environ["REALUI_HOST"] = args.host
    os.environ["REALUI_PORT"] = str(args.port)

    if target.suffix == ".py":
        if args.no_browser:
            os.environ["REALUI_NO_BROWSER"] = "1"
        if not args.prod:
            run_with_python_reloader(
                command=[sys.executable, str(target)],
                watch_dir=target.parent,
                url=url,
            )
        else:
            os.execv(sys.executable, [sys.executable, str(target)])
        return

    # Pour un dossier `ui/` ou un fichier `.realui`, on lance directement le mode preview autonome
    app = create_preview_app(target)
    app.run(
        host=args.host,
        port=args.port,
        reload=not args.prod,
        open_browser=not args.no_browser,
    )


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée principal de la CLI Real UI."""
    # Force l'encodage UTF-8 des flux standard sur Windows (y compris en sortie redirigée)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    parser = _build_parser()
    args = parser.parse_args(argv)

    handlers = {
        "init": _cmd_init,
        "preview": _cmd_preview,
        "demo": _cmd_demo,
        "setup-editor": _cmd_setup_editor,
        "run": _cmd_run,
        "fmt": _cmd_fmt,
        "check": _cmd_check,
    }
    try:
        handlers[args.command](args)
    except (KeyboardInterrupt, asyncio.CancelledError):
        log_info("Serveur arrêté.")
        sys.exit(0)


if __name__ == "__main__":
    main()
