from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class RealUISyntaxError(Exception):
    """Erreur de syntaxe précise contenant le fichier, la ligne et la colonne."""

    def __init__(self, message: str, filename: str, line: int, col: int) -> None:
        self.message = message
        self.filename = filename
        self.line = line
        self.col = col
        super().__init__(f"{filename}:{line}:{col} - {message}")


@dataclass(frozen=True)
class Token:
    """Unité lexicale produite par le Lexer avec sa position exacte."""

    kind: str
    value: Any
    line: int
    col: int


@dataclass
class Node:
    """Nœud de l'arbre syntaxique (AST) représentant un composant ou une directive (@for, @if)."""

    tag: str
    text: str | None = None
    props: dict[str, Any] = field(default_factory=dict)
    children: list[Node] = field(default_factory=list)
    line: int = 1
    col: int = 1
    # Position de fin du nœud (préparée pour le futur LSP et les annotations groupées)
    end_line: int = 1
    end_col: int = 1


@dataclass
class Document:
    """Représentation complète d'un fichier .realui analysé."""

    filename: str
    theme: dict[str, Any] = field(default_factory=dict)
    styles: dict[str, dict[str, Any]] = field(default_factory=dict)
    screens: dict[str, Node] = field(default_factory=dict)


class Lexer:
    """Découpe le texte brut d'un fichier .realui en une suite de tokens."""

    def __init__(self, source: str, filename: str = "<memory>") -> None:
        self.source = source
        self.filename = filename
        self.pos = 0
        self.line = 1
        self.col = 1
        self.length = len(source)

    def _peek(self, offset: int = 0) -> str:
        """Consulte un caractère à venir sans déplacer le curseur."""
        idx = self.pos + offset
        return self.source[idx] if idx < self.length else ""

    def _advance(self) -> str:
        """Consomme le caractère courant et met à jour ligne/colonne."""
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def tokenize(self) -> list[Token]:
        """Transforme toute la source en liste de tokens terminée par EOF."""
        tokens: list[Token] = []
        while self.pos < self.length:
            ch = self._peek()

            # Ignore les espaces et retours à la ligne
            if ch in " \t\r\n":
                self._advance()
                continue

            # Commentaire sur une ligne : // ... ou # ...
            if ch == "#" or (ch == "/" and self._peek(1) == "/"):
                while self.pos < self.length and self._peek() != "\n":
                    self._advance()
                continue

            # Commentaire multi-lignes : /* ... */
            if ch == "/" and self._peek(1) == "*":
                start_line, start_col = self.line, self.col
                self._advance()
                self._advance()
                closed = False
                while self.pos < self.length:
                    if self._peek() == "*" and self._peek(1) == "/":
                        self._advance()
                        self._advance()
                        closed = True
                        break
                    self._advance()
                if not closed:
                    raise RealUISyntaxError(
                        "Commentaire multi-lignes '/*' non fermé.",
                        self.filename,
                        start_line,
                        start_col,
                    )
                continue

            start_line, start_col = self.line, self.col

            if ch == "{":
                self._advance()
                tokens.append(Token("LBRACE", "{", start_line, start_col))
            elif ch == "}":
                self._advance()
                tokens.append(Token("RBRACE", "}", start_line, start_col))
            elif ch == "(":
                self._advance()
                tokens.append(Token("LPAREN", "(", start_line, start_col))
            elif ch == ")":
                self._advance()
                tokens.append(Token("RPAREN", ")", start_line, start_col))
            elif ch == ".":
                self._advance()
                tokens.append(Token("DOT", ".", start_line, start_col))
            elif ch == "=":
                self._advance()
                tokens.append(Token("EQUALS", "=", start_line, start_col))
            elif ch == ":":
                self._advance()
                tokens.append(Token("COLON", ":", start_line, start_col))
            elif ch == "@":
                tokens.append(self._read_directive(start_line, start_col))
            elif ch == '"':
                tokens.append(self._read_string(start_line, start_col))
            elif ch.isdigit():
                tokens.append(self._read_number(start_line, start_col))
            elif ch.isalpha() or ch == "_":
                tokens.append(self._read_ident(start_line, start_col))
            else:
                raise RealUISyntaxError(
                    f"Caractère inattendu : {ch!r}",
                    self.filename,
                    start_line,
                    start_col,
                )

        tokens.append(Token("EOF", None, self.line, self.col))
        return tokens

    def _read_directive(self, line: int, col: int) -> Token:
        """Lit une directive commençant par '@' (ex: @for, @if)."""
        self._advance()  # consomme '@'
        chars: list[str] = []
        while self.pos < self.length and (self._peek().isalnum() or self._peek() == "_"):
            chars.append(self._advance())
        if not chars:
            raise RealUISyntaxError(
                "Nom de directive attendu après '@' (ex: @for ou @if).",
                self.filename,
                line,
                col,
            )
        return Token("DIRECTIVE", "@" + "".join(chars), line, col)

    def _read_string(self, line: int, col: int) -> Token:
        """Lit une chaîne entre guillemets doubles avec gestion des échappements."""
        self._advance()
        chars: list[str] = []
        while self.pos < self.length:
            ch = self._advance()
            if ch == '"':
                return Token("STRING", "".join(chars), line, col)
            if ch == "\\":
                if self.pos >= self.length:
                    break
                nxt = self._advance()
                escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
                chars.append(escapes.get(nxt, nxt))
            elif ch == "\n":
                raise RealUISyntaxError(
                    "Chaîne de caractères non fermée avant la fin de ligne.",
                    self.filename,
                    line,
                    col,
                )
            else:
                chars.append(ch)
        raise RealUISyntaxError(
            "Chaîne de caractères non fermée.", self.filename, line, col
        )

    def _read_number(self, line: int, col: int) -> Token:
        """Lit un entier positif."""
        digits: list[str] = []
        while self.pos < self.length and self._peek().isdigit():
            digits.append(self._advance())
        return Token("NUMBER", int("".join(digits)), line, col)

    def _read_ident(self, line: int, col: int) -> Token:
        """Lit un identifiant ou un booléen (true / false)."""
        chars: list[str] = []
        while self.pos < self.length and (
            self._peek().isalnum() or self._peek() in "_-"
        ):
            chars.append(self._advance())
        word = "".join(chars)
        if word == "true":
            return Token("BOOL", True, line, col)
        if word == "false":
            return Token("BOOL", False, line, col)
        return Token("IDENT", word, line, col)


class Parser:
    """Construit un Document (AST) à partir des tokens produits par le Lexer."""

    def __init__(self, tokens: list[Token], filename: str = "<memory>") -> None:
        self.tokens = tokens
        self.filename = filename
        self.pos = 0

    def _cur(self) -> Token:
        """Retourne le token courant."""
        return self.tokens[self.pos]

    def _peek(self, offset: int = 1) -> Token:
        """Consulte un token futur sans avancer."""
        idx = self.pos + offset
        return self.tokens[idx] if idx < len(self.tokens) else self.tokens[-1]

    def _last(self) -> Token:
        """Retourne le dernier token consommé (pour calculer end_line/end_col)."""
        return self.tokens[max(0, self.pos - 1)]

    def _expect(self, kind: str, detail: str = "") -> Token:
        """Vérifie le type du token courant puis avance."""
        tok = self._cur()
        if tok.kind != kind:
            msg = detail or f"Attendu {kind}, reçu {tok.kind} ({tok.value!r})"
            raise RealUISyntaxError(msg, self.filename, tok.line, tok.col)
        self.pos += 1
        return tok

    def _parse_value(self) -> Any:
        """Lit une valeur littérale : chaîne, nombre ou booléen."""
        tok = self._cur()
        if tok.kind in ("STRING", "NUMBER", "BOOL"):
            self.pos += 1
            return tok.value
        raise RealUISyntaxError(
            f"Valeur attendue (chaîne, nombre ou booléen), reçu {tok.value!r}",
            self.filename,
            tok.line,
            tok.col,
        )

    def _parse_dotted_path(self) -> str:
        """Lit un chemin de variable simple ou imbriqué (ex: tasks ou user.tasks)."""
        parts = [self._expect("IDENT", "Nom de variable attendu").value]
        while self._cur().kind == "DOT":
            self.pos += 1
            parts.append(self._expect("IDENT", "Nom de champ attendu après '.'").value)
        return ".".join(parts)

    def _parse_condition(self) -> str:
        """Lit une condition pour @if : `var`, `not var`, `empty(var)` ou `not empty(var)`."""
        negated = False
        if self._cur().kind == "IDENT" and self._cur().value == "not":
            negated = True
            self.pos += 1

        if (
            self._cur().kind == "IDENT"
            and self._cur().value == "empty"
            and self._peek().kind == "LPAREN"
        ):
            self.pos += 2  # consomme 'empty' et '('
            inner = self._parse_dotted_path()
            self._expect("RPAREN", "Parenthèse fermante ')' attendue après empty(...)")
            expr = f"empty({inner})"
        else:
            expr = self._parse_dotted_path()

        return f"not {expr}" if negated else expr

    def parse(self) -> Document:
        """Analyse les blocs de premier niveau : theme, style et screen."""
        doc = Document(filename=self.filename)
        while self._cur().kind != "EOF":
            tok = self._expect("IDENT", "Déclaration attendue : theme, style ou screen")
            if tok.value == "theme":
                doc.theme.update(self._parse_kv_block())
            elif tok.value == "style":
                name = self._expect("IDENT", "Nom de style attendu après 'style'").value
                doc.styles[name] = self._parse_kv_block()
            elif tok.value == "screen":
                name = self._expect("IDENT", "Nom d'écran attendu après 'screen'").value
                self._expect("LBRACE", "Accolade ouvrante '{' attendue")
                children = self._parse_children()
                rbrace = self._expect("RBRACE", "Accolade fermante '}' attendue")
                doc.screens[name] = Node(
                    tag="screen",
                    props={"name": name},
                    children=children,
                    line=tok.line,
                    col=tok.col,
                    end_line=rbrace.line,
                    end_col=rbrace.col,
                )
            else:
                raise RealUISyntaxError(
                    f"Bloc racine inconnu : {tok.value!r} (attendu : theme, style, screen)",
                    self.filename,
                    tok.line,
                    tok.col,
                )
        return doc

    def _parse_kv_block(self) -> dict[str, Any]:
        """Analyse un bloc clé: valeur utilisé par theme {} et style {}."""
        self._expect("LBRACE", "Accolade ouvrante '{' attendue")
        values: dict[str, Any] = {}
        while self._cur().kind != "RBRACE":
            if self._cur().kind == "EOF":
                raise RealUISyntaxError(
                    "Bloc non fermé : '}' manquant",
                    self.filename,
                    self._cur().line,
                    self._cur().col,
                )
            key = self._expect("IDENT", "Nom de propriété attendu").value
            self._expect("COLON", f"':' attendu après '{key}'")
            values[key] = self._parse_value()
        self._expect("RBRACE")
        return values

    def _parse_children(self) -> list[Node]:
        """Analyse tous les composants et directives enfants jusqu'à '}'."""
        nodes: list[Node] = []
        while self._cur().kind not in ("RBRACE", "EOF"):
            nodes.append(self._parse_node())
        return nodes

    def _parse_directive_node(self) -> Node:
        """Analyse une directive de contrôle de rendu : @for ou @if."""
        dir_tok = self._expect("DIRECTIVE")

        if dir_tok.value == "@for":
            var_tok = self._expect("IDENT", "Nom de variable attendu après '@for' (ex: @for item in liste)")
            in_tok = self._expect("IDENT", "Mot-clé 'in' attendu dans '@for'")
            if in_tok.value != "in":
                raise RealUISyntaxError(
                    f"Mot-clé 'in' attendu dans '@for', reçu {in_tok.value!r}.",
                    self.filename,
                    in_tok.line,
                    in_tok.col,
                )
            iterable_path = self._parse_dotted_path()
            self._expect("LBRACE", "Accolade ouvrante '{' attendue après '@for'")
            children = self._parse_children()
            rbrace = self._expect("RBRACE", "Accolade fermante '}' manquante pour '@for'")
            return Node(
                tag="@for",
                props={"var": var_tok.value, "iterable": iterable_path},
                children=children,
                line=dir_tok.line,
                col=dir_tok.col,
                end_line=rbrace.line,
                end_col=rbrace.col,
            )

        if dir_tok.value == "@if":
            condition = self._parse_condition()
            self._expect("LBRACE", "Accolade ouvrante '{' attendue après '@if'")
            children = self._parse_children()
            rbrace = self._expect("RBRACE", "Accolade fermante '}' manquante pour '@if'")
            return Node(
                tag="@if",
                props={"condition": condition},
                children=children,
                line=dir_tok.line,
                col=dir_tok.col,
                end_line=rbrace.line,
                end_col=rbrace.col,
            )

        raise RealUISyntaxError(
            f"Directive inconnue : '{dir_tok.value}' (directives autorisées : @for, @if).",
            self.filename,
            dir_tok.line,
            dir_tok.col,
        )

    def _parse_node(self) -> Node:
        """Analyse un composant ou une directive dynamique (@for / @if)."""
        if self._cur().kind == "DIRECTIVE":
            return self._parse_directive_node()

        tag_tok = self._expect("IDENT", "Nom de composant attendu")
        text: str | None = None
        if self._cur().kind == "STRING":
            text = self._cur().value
            self.pos += 1

        props: dict[str, Any] = {}
        while self._cur().kind == "IDENT" and self._peek().kind == "EQUALS":
            key = self._cur().value
            self.pos += 2
            props[key] = self._parse_value()

        children: list[Node] = []
        if self._cur().kind == "LBRACE":
            self.pos += 1
            children = self._parse_children()
            rbrace = self._expect(
                "RBRACE", f"Accolade fermante '}}' manquante pour '{tag_tok.value}'"
            )
            end_line, end_col = rbrace.line, rbrace.col
        else:
            last_tok = self._last()
            end_line, end_col = last_tok.line, last_tok.col

        return Node(
            tag=tag_tok.value,
            text=text,
            props=props,
            children=children,
            line=tag_tok.line,
            col=tag_tok.col,
            end_line=end_line,
            end_col=end_col,
        )


def parse_file(path: str | Path, *, strict: bool = True) -> Document:
    """Lit un fichier .realui sur le disque, le valide et retourne son AST."""
    file_path = Path(path)
    source = file_path.read_text(encoding="utf-8")
    return parse_source(source, filename=str(file_path), strict=strict)


def parse_source(source: str, filename: str = "<memory>", *, strict: bool = True) -> Document:
    """Analyse une chaîne .realui, applique la validation stricte et retourne son AST."""
    if strict:
        from realui.validator import validate_indentation

        validate_indentation(source, filename=filename)

    tokens = Lexer(source, filename=filename).tokenize()
    doc = Parser(tokens, filename=filename).parse()

    if strict:
        from realui.validator import validate_document

        validate_document(doc)

    return doc