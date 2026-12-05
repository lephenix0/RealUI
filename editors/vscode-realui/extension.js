"use strict";

const vscode = require("vscode");

/**
 * Mots-clés de blocs Real UI reconnus pour les labels de fermeture.
 */
const BLOCK_KEYWORDS = new Set([
  "screen",
  "component",
  "theme",
  "style",
  "shell",
  "sidebar",
  "table",
  "columns",
  "table_row",
  "tabs",
  "tab",
  "modal",
  "form",
  "select",
  "card",
  "row",
  "column",
  "header",
  "body",
  "grid",
  "section",
  "@if",
  "@else",
  "@for",
]);

/**
 * Type de décoration utilisé pour les annotations fantômes en fin de ligne.
 */
let annotationDecorationType = null;

/**
 * Minuteurs de debounce indexés par URI de document.
 * @type {Map<string, NodeJS.Timeout>}
 */
const pendingTimers = new Map();

/**
 * Extrait un label lisible à partir de l'en-tête d'un bloc Real UI avant `{`.
 * @param {string} headerText
 * @returns {string}
 */
function extractBlockLabel(headerText) {
  const cleaned = headerText.replace(/^\s*\}\s*/, "").trim();
  if (!cleaned) {
    return "bloc";
  }

  // Correspondance sur les directives ou mots-clés de tête (ex: @if, @else, @for, screen, form...)
  const headMatch = /^(@[A-Za-z_][A-Za-z0-9_-]*|[A-Za-z_][A-Za-z0-9_-]*)\b(.*)$/.exec(cleaned);
  if (!headMatch) {
    return "";
  }

  const keyword = headMatch[1];
  const rest = headMatch[2].trim();

  // Cas particulier : "} @else if ... {" ou "@else {"
  if (keyword === "@else") {
    if (/^if\b/.test(rest)) {
      return "@else if";
    }
    return "@else";
  }

  if (!BLOCK_KEYWORDS.has(keyword)) {
    return keyword;
  }

  // screen "dashboard" / tab "Général" / component UserCard
  const quotedName = /^"([^"]+)"/.exec(rest);
  if (quotedName) {
    return `${keyword} "${quotedName[1]}"`;
  }

  // Sélecteur #id explicite ou attribut id="..."
  const hashId = /(?:^|\s)(#[A-Za-z_][A-Za-z0-9_-]*)/.exec(rest);
  if (hashId) {
    return `${keyword} ${hashId[1]}`;
  }

  const attrId = /\bid\s*=\s*"([^"]+)"/.exec(rest);
  if (attrId) {
    return `${keyword} #${attrId[1]}`;
  }

  // screen dashboard / component MonComposant
  if (keyword === "screen" || keyword === "component") {
    const namedIdent = /^([A-Za-z_][A-Za-z0-9_-]*)/.exec(rest);
    if (namedIdent) {
      return `${keyword} ${namedIdent[1]}`;
    }
  }

  return keyword;
}

/**
 * Supprime commentaires et chaînes pour analyser les attributs d'une ligne sans faux positifs,
 * tout en conservant l'extraction des valeurs des attributs attendus.
 * @param {string} line
 * @returns {string}
 */
function stripCommentsFromLine(line) {
  let out = "";
  let inString = false;
  let escapeNext = false;

  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    const next = i + 1 < line.length ? line[i + 1] : "";

    if (inString) {
      out += ch;
      if (escapeNext) {
        escapeNext = false;
      } else if (ch === "\\") {
        escapeNext = true;
      } else if (ch === '"') {
        inString = false;
      }
      continue;
    }

    if (ch === '"') {
      inString = true;
      out += ch;
      continue;
    }

    if ((ch === "/" && next === "/") || ch === "#") {
      break;
    }

    if (ch === "/" && next === "*") {
      const endIdx = line.indexOf("*/", i + 2);
      if (endIdx === -1) {
        break;
      }
      i = endIdx + 1;
      out += " ";
      continue;
    }

    out += ch;
  }

  return out;
}

/**
 * Calcule les indices de navigation/action/composant présents sur une ligne.
 * @param {string} lineText
 * @returns {string[]}
 */
function extractActionHints(lineText) {
  const code = stripCommentsFromLine(lineText);
  if (!code.trim()) {
    return [];
  }

  const hints = [];

  const navRegex = /\bnavigate\s*=\s*"([^"]+)"/g;
  let match;
  while ((match = navRegex.exec(code)) !== null) {
    hints.push(`écran: ${match[1]}`);
  }

  const actionRegex = /\b(?:close_action|action)\s*=\s*"([^"]+)"/g;
  while ((match = actionRegex.exec(code)) !== null) {
    hints.push(`action: ${match[1]}`);
  }

  const useMatch = /^\s*use\s+(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_.-]*))/.exec(code);
  if (useMatch) {
    const comp = useMatch[1] || useMatch[2];
    if (comp) {
      hints.push(`composant: ${comp}`);
    }
  }

  return hints;
}

/**
 * Effectue une analyse lexicale légère du document pour associer chaque `}` fermant
 * un bloc multi-lignes à son label d'ouverture, sans être trompé par les chaînes ou commentaires.
 * @param {vscode.TextDocument} document
 * @param {{ showClosingLabels: boolean, showActionHints: boolean }} options
 * @returns {vscode.DecorationOptions[]}
 */
function computeDecorations(document, options) {
  const lineCount = document.lineCount;
  const closingLabelsByLine = new Map();
  const stack = [];

  let inBlockComment = false;
  let headerBuffer = "";
  let headerStartLine = 0;

  for (let lineIdx = 0; lineIdx < lineCount; lineIdx++) {
    const lineText = document.lineAt(lineIdx).text;
    let inString = false;
    let escapeNext = false;

    for (let i = 0; i < lineText.length; i++) {
      const ch = lineText[i];
      const next = i + 1 < lineText.length ? lineText[i + 1] : "";

      if (inBlockComment) {
        if (ch === "*" && next === "/") {
          inBlockComment = false;
          i++;
        }
        continue;
      }

      if (inString) {
        headerBuffer += ch;
        if (escapeNext) {
          escapeNext = false;
        } else if (ch === "\\") {
          escapeNext = true;
        } else if (ch === '"') {
          inString = false;
        }
        continue;
      }

      if (ch === '"') {
        if (!headerBuffer.trim()) {
          headerStartLine = lineIdx;
        }
        inString = true;
        headerBuffer += ch;
        continue;
      }

      // Commentaires de fin de ligne `//` ou `#` (hors sélecteur `#id` précédé d'un mot-clé)
      if (ch === "/" && next === "/") {
        break;
      }
      if (ch === "#" && /^\s*$/.test(lineText.slice(0, i))) {
        break;
      }

      if (ch === "/" && next === "*") {
        inBlockComment = true;
        i++;
        continue;
      }

      if (ch === "{") {
        const openLine = headerBuffer.trim() ? headerStartLine : lineIdx;
        const label = extractBlockLabel(headerBuffer);
        stack.push({ openLine, label });
        headerBuffer = "";
        headerStartLine = lineIdx;
        continue;
      }

      if (ch === "}") {
        const entry = stack.pop();
        if (entry && entry.label && entry.openLine < lineIdx) {
          closingLabelsByLine.set(lineIdx, entry.label);
        }
        headerBuffer = "";
        headerStartLine = lineIdx;
        continue;
      }

      if (ch === ";" || ch === "\n") {
        headerBuffer = "";
        headerStartLine = lineIdx;
        continue;
      }

      if (!headerBuffer.trim() && !/\s/.test(ch)) {
        headerStartLine = lineIdx;
      }
      headerBuffer += ch;
    }

    // Une fin de ligne sans accolade ouvrante réinitialise un en-tête non-bloc
    // uniquement si la ligne ne continue pas une déclaration de bloc multi-lignes.
    if (headerBuffer.trim() && !/[,(\[]\s*$/.test(headerBuffer.trim())) {
      const trimmed = headerBuffer.trim();
      const firstWord = /^(@[A-Za-z_][A-Za-z0-9_-]*|[A-Za-z_][A-Za-z0-9_-]*)/.exec(trimmed);
      if (!firstWord || !BLOCK_KEYWORDS.has(firstWord[1])) {
        headerBuffer = "";
      }
    }
  }

  /** @type {vscode.DecorationOptions[]} */
  const decorations = [];

  for (let lineIdx = 0; lineIdx < lineCount; lineIdx++) {
    const line = document.lineAt(lineIdx);
    const closingLabel = options.showClosingLabels ? closingLabelsByLine.get(lineIdx) : undefined;

    let annotationText = "";
    if (closingLabel) {
      annotationText = `// ${closingLabel}`;
    } else if (options.showActionHints) {
      const hints = extractActionHints(line.text);
      if (hints.length > 0) {
        annotationText = `// \u2192 ${hints.join(" \u00b7 ")}`;
      }
    }

    if (!annotationText) {
      continue;
    }

    const pos = line.range.end;
    decorations.push({
      range: new vscode.Range(pos, pos),
      renderOptions: {
        after: {
          contentText: annotationText,
        },
      },
    });
  }

  return decorations;
}

/**
 * Lit la configuration utilisateur pour Real UI.
 * @param {vscode.TextDocument} document
 * @returns {{ showClosingLabels: boolean, showActionHints: boolean }}
 */
function getOptions(document) {
  const cfg = vscode.workspace.getConfiguration("realui", document.uri);
  return {
    showClosingLabels: cfg.get("showClosingLabels", true),
    showActionHints: cfg.get("showActionHints", true),
  };
}

/**
 * Applique immédiatement les décorations à un éditeur si son document est en `.realui`.
 * @param {vscode.TextEditor | undefined} editor
 */
function updateEditorDecorations(editor) {
  if (!editor || !annotationDecorationType) {
    return;
  }

  const doc = editor.document;
  if (doc.languageId !== "realui") {
    editor.setDecorations(annotationDecorationType, []);
    return;
  }

  const options = getOptions(doc);
  if (!options.showClosingLabels && !options.showActionHints) {
    editor.setDecorations(annotationDecorationType, []);
    return;
  }

  const decorations = computeDecorations(doc, options);
  editor.setDecorations(annotationDecorationType, decorations);
}

/**
 * Met à jour tous les éditeurs visibles affichant le document cible (ou tous si non précisé).
 * @param {vscode.TextDocument | undefined} targetDoc
 */
function updateVisibleEditors(targetDoc) {
  for (const editor of vscode.window.visibleTextEditors) {
    if (!targetDoc || editor.document.uri.toString() === targetDoc.uri.toString()) {
      updateEditorDecorations(editor);
    }
  }
}

/**
 * Planifie une mise à jour avec anti-rebond (~80 ms) après modification du texte.
 * @param {vscode.TextDocument} document
 */
function scheduleUpdate(document) {
  if (document.languageId !== "realui") {
    return;
  }

  const key = document.uri.toString();
  const existing = pendingTimers.get(key);
  if (existing) {
    clearTimeout(existing);
  }

  const timer = setTimeout(() => {
    pendingTimers.delete(key);
    updateVisibleEditors(document);
  }, 80);

  pendingTimers.set(key, timer);
}

/**
 * Point d'entrée de l'extension VS Code / Antigravity pour Real UI.
 * @param {vscode.ExtensionContext} context
 */
function activate(context) {
  annotationDecorationType = vscode.window.createTextEditorDecorationType({
    after: {
      color: new vscode.ThemeColor("editorCodeLens.foreground"),
      margin: "0 0 0 1.2em",
      fontStyle: "italic",
    },
  });

  context.subscriptions.push(
    annotationDecorationType,
    vscode.window.onDidChangeActiveTextEditor((editor) => {
      updateEditorDecorations(editor);
    }),
    vscode.window.onDidChangeVisibleTextEditors(() => {
      updateVisibleEditors(undefined);
    }),
    vscode.workspace.onDidChangeTextDocument((event) => {
      scheduleUpdate(event.document);
    }),
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration("realui")) {
        updateVisibleEditors(undefined);
      }
    }),
    vscode.workspace.onDidCloseTextDocument((doc) => {
      const key = doc.uri.toString();
      const timer = pendingTimers.get(key);
      if (timer) {
        clearTimeout(timer);
        pendingTimers.delete(key);
      }
    })
  );

  // Décoration initiale des éditeurs déjà ouverts à l'activation
  updateVisibleEditors(undefined);
}

/**
 * Libère les minuteurs et décorations à la désactivation de l'extension.
 */
function deactivate() {
  for (const timer of pendingTimers.values()) {
    clearTimeout(timer);
  }
  pendingTimers.clear();

  if (annotationDecorationType) {
    annotationDecorationType.dispose();
    annotationDecorationType = null;
  }
}

module.exports = {
  activate,
  deactivate,
};
