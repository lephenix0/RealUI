from __future__ import annotations

import re
from pathlib import Path

INDENT_UNIT = "  "


def _expand_inline_braces(source: str) -> str:
    """
    Découpe proprement les blocs écrits sur une seule ligne (ex: `card { text "Hi" }`)
    tout en ignorant complètement le contenu des chaînes "..." et des commentaires.
    """
    out: list[str] = []
    i = 0
    length = len(source)
    in_string = False
    in_line_comment = False
    in_block_comment = False

    while i < length:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < length else ""

        if in_line_comment:
            out.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            out.append(ch)
            if ch == "*" and nxt == "/":
                out.append("/")
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue

        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < length:
                out.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        # Détection d'une chaîne
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue

        # Détection des commentaires
        if ch == "#" or (ch == "/" and nxt == "/"):
            in_line_comment = True
            out.append(ch)
            i += 1
            continue

        if ch == "/" and nxt == "*":
            in_block_comment = True
            out.append("/*")
            i += 2
            continue

        # Place toujours un saut de ligne après '{' si du code suit sur la même ligne
        if ch == "{":
            out.append("{")
            j = i + 1
            while j < length and source[j] in " \t":
                j += 1
            if j < length and source[j] not in ("\n", "\r", "#") and not (
                source[j] == "/" and j + 1 < length and source[j + 1] in ("/", "*")
            ):
                out.append("\n")
                i = j
                continue
            i += 1
            continue

        # Place toujours '}' sur sa propre ligne
        if ch == "}":
            # Si du code précède '}' sur la ligne courante, on insère un saut de ligne avant
            tail = "".join(out).rsplit("\n", 1)[-1]
            if tail.strip():
                out.append("\n")
            out.append("}")
            j = i + 1
            while j < length and source[j] in " \t":
                j += 1
            if j < length and source[j] not in ("\n", "\r", "#") and not (
                source[j] == "/" and j + 1 < length and source[j + 1] in ("/", "*")
            ):
                out.append("\n")
                i = j
                continue
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def _split_code_and_comment(line: str, in_block_comment: bool) -> tuple[str, str, bool]:
    """Sépare la partie code d'une ligne de son commentaire de fin de ligne éventuel."""
    if in_block_comment:
        end_idx = line.find("*/")
        if end_idx == -1:
            return "", line.strip(), True
        # Fin du commentaire multi-lignes sur cette ligne
        return "", line.strip(), False

    in_string = False
    i = 0
    length = len(line)
    while i < length:
        ch = line[i]
        nxt = line[i + 1] if i + 1 < length else ""

        if in_string:
            if ch == "\\" and i + 1 < length:
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            i += 1
            continue

        if ch == "#" or (ch == "/" and nxt == "/"):
            return line[:i].strip(), line[i:].strip(), False

        if ch == "/" and nxt == "*":
            close_idx = line.find("*/", i + 2)
            still_open = close_idx == -1
            return line[:i].strip(), line[i:].strip(), still_open

        i += 1

    return line.strip(), "", False


def _normalize_code_spacing(code: str) -> str:
    """Nettoie les espaces superflus hors chaînes (avant '{', autour de ':')."""
    if not code:
        return ""

    # Protège les chaînes "..." pendant le nettoyage des espaces
    strings: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        strings.append(match.group(0))
        return f"__RUI_STR_{len(strings) - 1}__"

    masked = re.sub(r'"(?:\\.|[^"\\])*"', _stash, code)
    # Remplace les suites d'espaces/tabs par un espace unique
    masked = re.sub(r"[ \t]+", " ", masked).strip()
    # Garantit un espace propre avant '{'
    masked = re.sub(r"\s*\{$", " {", masked)
    # Normalise `clé : valeur` -> `clé: valeur` dans les blocs theme/style
    masked = re.sub(r"^([a-zA-Z_][a-zA-Z0-9_-]*)\s*:\s*", r"\1: ", masked)
    # Normalise `prop = val` -> `prop=val` sur les composants
    masked = re.sub(r"([a-zA-Z_][a-zA-Z0-9_-]*)\s*=\s*", r"\1=", masked)

    # Restaure les chaînes originales à l'identique
    for idx, original in enumerate(strings):
        masked = masked.replace(f"__RUI_STR_{idx}__", original)

    return masked


def format_source(source: str) -> str:
    """
    Reformate une source .realui selon les normes officielles Real UI :
    2 espaces par niveau, accolades propres et préservation de tous les commentaires.
    """
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    expanded = _expand_inline_braces(normalized)

    formatted_lines: list[str] = []
    depth = 0
    in_block_comment = False
    consecutive_blanks = 0

    for raw_line in expanded.splitlines():
        if not raw_line.strip():
            consecutive_blanks += 1
            # Limite les lignes vides consécutives à une seule
            if consecutive_blanks == 1 and formatted_lines:
                formatted_lines.append("")
            continue

        consecutive_blanks = 0
        was_in_block = in_block_comment
        code, comment, in_block_comment = _split_code_and_comment(raw_line, in_block_comment)

        # Ligne uniquement constituée d'un commentaire
        if not code:
            indent = INDENT_UNIT * depth
            if was_in_block and not comment.startswith("/*"):
                formatted_lines.append(f"{indent}{comment}")
            else:
                formatted_lines.append(f"{indent}{comment}")
            continue

        clean_code = _normalize_code_spacing(code)

        # Si la ligne ferme un bloc, on recule l'indentation avant d'écrire '}'
        if clean_code == "}":
            depth = max(0, depth - 1)

        indent = INDENT_UNIT * depth
        if comment:
            formatted_lines.append(f"{indent}{clean_code} {comment}")
        else:
            formatted_lines.append(f"{indent}{clean_code}")

        # Si la ligne ouvre un bloc, le niveau suivant est indenté de +2 espaces
        if clean_code.endswith("{"):
            depth += 1

    # Supprime les lignes vides de fin et ajoute un saut de ligne final standard
    while formatted_lines and formatted_lines[-1] == "":
        formatted_lines.pop()

    return "\n".join(formatted_lines) + "\n"


def format_file(path: str | Path, check_only: bool = False) -> bool:
    """
    Formate un fichier .realui sur le disque.
    Retourne True si le fichier a été modifié (ou nécessite un formatage en mode --check).
    """
    target = Path(path)
    original = target.read_text(encoding="utf-8")
    formatted = format_source(original)
    changed = original != formatted

    if changed and not check_only:
        target.write_text(formatted, encoding="utf-8")

    return changed