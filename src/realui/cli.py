from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from realui.api import ui
from realui.formatter import format_file
from realui.logger import log_error, log_info, log_warn
from realui.reloader import run_with_python_reloader


def _collect_realui_files(target: Path) -> list[Path]:
    """Récupère un fichier .realui ou tous les fichiers .realui d'un dossier."""
    if target.is_file():
        return [target]
    return sorted(target.rglob("*.realui"))


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée de la CLI Real UI (`realui run`, `realui fmt`)."""
    parser = argparse.ArgumentParser(prog="realui", description="Real UI CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Commande : realui run (supporte main.py, un fichier .realui ou un dossier modulaire ui/)
    run_cmd = subparsers.add_parser("run", help="Lance une application .py, .realui ou un dossier ui/")
    run_cmd.add_argument(
        "target",
        nargs="?",
        default="main.py",
        help="Fichier Python (main.py), interface (.realui) ou dossier modulaire (ui/) à lancer",
    )
    run_cmd.add_argument("--host", default="127.0.0.1")
    run_cmd.add_argument("--port", type=int, default=8000)
    run_cmd.add_argument("--prod", action="store_true", help="Mode production (sans Hot Reload)")
    run_cmd.add_argument("--no-browser", action="store_true", help="N'ouvre pas le navigateur")

    # Commande : realui fmt
    fmt_cmd = subparsers.add_parser("fmt", help="Formate automatiquement les fichiers .realui")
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

    args = parser.parse_args(argv)

    if args.command == "fmt":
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
        return

    if args.command == "run":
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

        # Déduit un titre lisible depuis le nom du fichier ou du dossier modulaire
        app_title = target.name.capitalize() if target.is_dir() else target.stem.capitalize()
        ui.load(target, title=app_title)
        ui.run(
            host=args.host,
            port=args.port,
            reload=not args.prod,
            open_browser=not args.no_browser,
        )


if __name__ == "__main__":
    main()