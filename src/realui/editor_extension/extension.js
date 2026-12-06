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
  "sidebar_footer",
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
 * Grands blocs structurants affichant un repère d'ouverture en mode `guided`.
 * Les petits conteneurs (`row`, `column`, `card`, `header`, `body`) restent discrets.
 */
const OPENING_HINT_BLOCKS = new Set([
  "screen",
  "component",
  "theme",
  "shell",
  "sidebar",
  "form",
  "modal",
  "table",
  "tabs",
  "@for",
]);

/**
 * Rôles métier bilingues affichés en mode `guided`.
 */
const BLOCK_ROLES = {
  screen: { fr: "écran", en: "screen" },
  component: { fr: "composant", en: "component" },
  theme: { fr: "thème global", en: "global theme" },
  shell: { fr: "mise en page", en: "layout" },
  sidebar: { fr: "barre latérale", en: "sidebar" },
  sidebar_footer: { fr: "pied latéral", en: "sidebar footer" },
  form: { fr: "formulaire", en: "form" },
  modal: { fr: "fenêtre", en: "modal" },
  table: { fr: "tableau", en: "table" },
  tabs: { fr: "onglets", en: "tabs" },
  tab: { fr: "onglet", en: "tab" },
  select: { fr: "liste", en: "select" },
  style: { fr: "style", en: "style" },
  "@for": { fr: "boucle", en: "loop" },
  "@if": { fr: "condition", en: "condition" },
  "@else": { fr: "sinon", en: "else" },
};

const HINT_MODES = ["guided", "minimal", "off"];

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
 * Extrait un mot-clé et un label lisible à partir de l'en-tête d'un bloc Real UI avant `{`.
 * @param {string} headerText
 * @returns {{ keyword: string, label: string }}
 */
function extractBlockInfo(headerText) {
  const cleaned = headerText.replace(/^\s*\}\s*/, "").trim();
  if (!cleaned) {
    return { keyword: "", label: "bloc" };
  }

  const headMatch = /^(@[A-Za-z_][A-Za-z0-9_-]*|[A-Za-z_][A-Za-z0-9_-]*)\b(.*)$/.exec(cleaned);
  if (!headMatch) {
    return { keyword: "", label: "" };
  }

  const keyword = headMatch[1];
  const rest = headMatch[2].trim();

  if (keyword === "@else") {
    if (/^if\b/.test(rest)) {
      return { keyword: "@if", label: "@else if" };
    }
    return { keyword: "@else", label: "@else" };
  }

  if (!BLOCK_KEYWORDS.has(keyword)) {
    return { keyword, label: keyword };
  }

  // tab "Général" / screen "dashboard"
  const quotedName = /^"([^"]+)"/.exec(rest);
  if (quotedName) {
    return { keyword, label: `${keyword} "${quotedName[1]}"` };
  }

  // Sélecteur #id explicite ou attribut id="..."
  const hashId = /(?:^|\s)(#[A-Za-z_][A-Za-z0-9_-]*)/.exec(rest);
  if (hashId) {
    return { keyword, label: `${keyword} ${hashId[1]}` };
  }

  const attrId = /\bid\s*=\s*"([^"]+)"/.exec(rest);
  if (attrId) {
    return { keyword, label: `${keyword} #${attrId[1]}` };
  }

  // screen dashboard / component MonComposant / style carte
  if (keyword === "screen" || keyword === "component" || keyword === "style") {
    const namedIdent = /^([A-Za-z_][A-Za-z0-9_-]*)/.exec(rest);
    if (namedIdent) {
      return { keyword, label: `${keyword} ${namedIdent[1]}` };
    }
  }

  return { keyword, label: keyword };
}

/**
 * Supprime commentaires et chaînes hors attributs pour analyser les appels d'une ligne.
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

    if ((ch === "/" && next === "/") || (ch === "#" && /^\s*$/.test(line.slice(0, i)))) {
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
 * Calcule les indices localisés de navigation/action/composant présents sur une ligne.
 * @param {string} lineText
 * @param {"fr" | "en"} lang
 * @param {"guided" | "minimal"} mode
 * @returns {string[]}
 */
function extractActionHints(lineText, lang, mode) {
  const code = stripCommentsFromLine(lineText);
  if (!code.trim()) {
    return [];
  }

  const hints = [];

  const navRegex = /\bnavigate\s*=\s*"([^"]+)"/g;
  let match;
  while ((match = navRegex.exec(code)) !== null) {
    if (mode === "guided") {
      hints.push(lang === "fr" ? `ouvre l'écran : ${match[1]}` : `opens screen: ${match[1]}`);
    } else {
      hints.push(lang === "fr" ? `écran : ${match[1]}` : `screen: ${match[1]}`);
    }
  }

  const actionRegex = /\b(?:close_action|action)\s*=\s*"([^"]+)"/g;
  while ((match = actionRegex.exec(code)) !== null) {
    if (mode === "guided") {
      hints.push(lang === "fr" ? `déclenche : ${match[1]}` : `triggers: ${match[1]}`);
    } else {
      hints.push(`action: ${match[1]}`);
    }
  }

  const useMatch = /^\s*use\s+(?:"([^"]+)"|([A-Za-z_][A-Za-z0-9_.-]*))/.exec(code);
  if (useMatch) {
    const comp = useMatch[1] || useMatch[2];
    if (comp) {
      if (mode === "guided") {
        hints.push(lang === "fr" ? `insère : ${comp}` : `uses component: ${comp}`);
      } else {
        hints.push(lang === "fr" ? `composant : ${comp}` : `component: ${comp}`);
      }
    }
  }

  return hints;
}

/**
 * Formate le texte d'ouverture (`↳`) pour les grands blocs en mode `guided`.
 * @param {{ keyword: string, label: string }} info
 * @param {"fr" | "en"} lang
 * @returns {string}
 */
function formatOpeningLabel(info, lang) {
  const prefix = lang === "fr" ? "début" : "start";
  const roleMap = BLOCK_ROLES[info.keyword];
  const role = roleMap ? roleMap[lang] : "";
  if (role && info.keyword !== "screen" && info.keyword !== "component" && info.keyword !== "theme") {
    return `// \u21b3 ${prefix} ${info.label} \u00b7 ${role}`;
  }
  return `// \u21b3 ${prefix} ${info.label}`;
}

/**
 * Formate le texte de fermeture (`↩`) selon la langue et le mode (`guided` ou `minimal`).
 * @param {{ keyword: string, label: string }} info
 * @param {"fr" | "en"} lang
 * @param {"guided" | "minimal"} mode
 * @returns {string}
 */
function formatClosingLabel(info, lang, mode) {
  if (mode === "minimal") {
    return `// \u21a9 ${info.label}`;
  }
  const prefix = lang === "fr" ? "fin" : "end";
  const roleMap = BLOCK_ROLES[info.keyword];
  const role = roleMap ? roleMap[lang] : "";
  if (role) {
    return `// \u21a9 ${prefix} ${info.label} \u00b7 ${role}`;
  }
  return `// \u21a9 ${prefix} ${info.label}`;
}

/**
 * Analyse le document `.realui` en ignorant chaînes et commentaires pour produire
 * les annotations d'ouverture (`↳`), d'action (`→`) et de fermeture (`↩`).
 * @param {vscode.TextDocument} document
 * @param {{ hintMode: string, lang: "fr" | "en", showClosingLabels: boolean, showActionHints: boolean }} options
 * @returns {vscode.DecorationOptions[]}
 */
function computeDecorations(document, options) {
  if (options.hintMode === "off") {
    return [];
  }

  const lineCount = document.lineCount;
  const openingLabelsByLine = new Map();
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
        const info = extractBlockInfo(headerBuffer);
        stack.push({ openLine, info, braceLine: lineIdx });
        if (
          options.hintMode === "guided" &&
          OPENING_HINT_BLOCKS.has(info.keyword) &&
          !openingLabelsByLine.has(lineIdx)
        ) {
          openingLabelsByLine.set(lineIdx, info);
        }
        headerBuffer = "";
        headerStartLine = lineIdx;
        continue;
      }

      if (ch === "}") {
        const entry = stack.pop();
        if (entry && entry.info.label && entry.openLine < lineIdx) {
          closingLabelsByLine.set(lineIdx, entry.info);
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
  const effectiveMode = options.hintMode === "minimal" ? "minimal" : "guided";

  for (let lineIdx = 0; lineIdx < lineCount; lineIdx++) {
    const line = document.lineAt(lineIdx);
    const closingInfo = options.showClosingLabels ? closingLabelsByLine.get(lineIdx) : undefined;
    const actionHints = options.showActionHints
      ? extractActionHints(line.text, options.lang, effectiveMode)
      : [];
    const openingInfo =
      effectiveMode === "guided" ? openingLabelsByLine.get(lineIdx) : undefined;

    let annotationText = "";
    if (closingInfo) {
      annotationText = formatClosingLabel(closingInfo, options.lang, effectiveMode);
    } else if (actionHints.length > 0) {
      annotationText = `// \u2192 ${actionHints.join(" \u00b7 ")}`;
    } else if (openingInfo) {
      annotationText = formatOpeningLabel(openingInfo, options.lang);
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
 * Résout la configuration utilisateur et la langue active (FR/EN automatique).
 * @param {vscode.TextDocument} document
 * @returns {{ hintMode: string, lang: "fr" | "en", showClosingLabels: boolean, showActionHints: boolean }}
 */
function getOptions(document) {
  const cfg = vscode.workspace.getConfiguration("realui", document.uri);
  const rawLang = cfg.get("hintLanguage", "auto");
  let lang = "en";
  if (rawLang === "fr" || rawLang === "en") {
    lang = rawLang;
  } else {
    const envLang = String(vscode.env.language || "").toLowerCase();
    lang = envLang.startsWith("fr") ? "fr" : "en";
  }

  const rawMode = cfg.get("hintMode", "guided");
  const hintMode = HINT_MODES.includes(rawMode) ? rawMode : "guided";

  return {
    hintMode,
    lang,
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
  if (
    options.hintMode === "off" ||
    (!options.showClosingLabels && !options.showActionHints && options.hintMode !== "guided")
  ) {
    editor.setDecorations(annotationDecorationType, []);
    return;
  }

  const decorations = computeDecorations(doc, options);
  editor.setDecorations(annotationDecorationType, decorations);
}

/**
 * Met à jour immédiatement tous les éditeurs visibles affichant le document cible.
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
 * Planifie une mise à jour rapide (~25 ms) lors de la saisie au clavier.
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
  }, 25);

  pendingTimers.set(key, timer);
}

/**
 * Bascule en 1 clic entre les modes `guided` -> `minimal` -> `off` -> `guided`.
 */
async function toggleHintModeCommand() {
  const activeDoc = vscode.window.activeTextEditor ? vscode.window.activeTextEditor.document : undefined;
  const cfg = vscode.workspace.getConfiguration("realui", activeDoc ? activeDoc.uri : undefined);
  const current = cfg.get("hintMode", "guided");
  const idx = HINT_MODES.indexOf(current);
  const nextMode = HINT_MODES[(idx + 1) % HINT_MODES.length];

  await cfg.update("hintMode", nextMode, vscode.ConfigurationTarget.Global);
  updateVisibleEditors(undefined);

  const envLang = String(vscode.env.language || "").toLowerCase();
  const rawLang = cfg.get("hintLanguage", "auto");
  const isFr = rawLang === "fr" || (rawLang === "auto" && envLang.startsWith("fr"));
  const labelsFr = { guided: "Guidé", minimal: "Minimal", off: "Désactivé" };
  const labelsEn = { guided: "Guided", minimal: "Minimal", off: "Off" };
  const label = isFr ? labelsFr[nextMode] : labelsEn[nextMode];
  vscode.window.setStatusBarMessage(
    isFr ? `Real UI : mode indices « ${label} »` : `Real UI: hint mode "${label}"`,
    2500
  );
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
    vscode.commands.registerCommand("realui.toggleHintMode", toggleHintModeCommand),
    vscode.workspace.onDidOpenTextDocument((doc) => {
      updateVisibleEditors(doc);
    }),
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

  // Décoration immédiate (0 ms) des éditeurs déjà ouverts à l'activation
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
