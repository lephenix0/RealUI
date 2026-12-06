(function () {
  "use strict";

  const THEME_STORAGE_KEY = "realui-docs-theme";
  const LANG_STORAGE_KEY = "realui-docs-lang";

  const TRANSLATIONS = {
    en: {
      nav_syntax: "Syntax",
      nav_features: "Features",
      nav_quickstart: "Quickstart",
      nav_roadmap: "Roadmap",
      hero_badge: "Open-Source • Apache-2.0 • Python 3.11+",
      hero_title_main: "Declarative UI for Python backends.",
      hero_title_sub: "Write .realui, compile to the web.",
      hero_subtitle:
        "Zero HTML, CSS, or JavaScript to write. Real UI compiles .realui to a pure JSON IR and then to the web (compiled HTML/CSS + a lightweight, CSP-hardened client runtime), with zero Node.js, zero NPM, and zero build step.",
      cta_quickstart: "Quickstart",
      cta_github: "View on GitHub",
      copy_label: "Copy",
      copied_label: "Copied!",
      syntax_eyebrow: "Code vs Interface",
      syntax_title: "Readable declarations compiled to the web.",
      syntax_desc:
        "Write only your .realui screens and Python async actions—zero HTML, zero CSS, and zero JavaScript to write. Real UI compiles to a pure JSON IR, then to HTML/CSS with a lightweight client runtime.",
      preview_to_light: "Light Preview",
      preview_to_dark: "Dark Preview",
      mock_invoices: "Invoices",
      mock_clients: "Clients",
      mock_history: "History",
      mock_settings: "Settings",
      mock_signout: "Sign out",
      mock_title: "Orders & Billing",
      mock_view_code: "View code",
      mock_new_invoice: "New invoice",
      mock_kpi_total: "Total billed",
      mock_kpi_paid: "Paid",
      mock_kpi_pending: "Pending",
      mock_col_ref: "Ref",
      mock_col_client: "Client",
      mock_col_amount: "Amount",
      mock_col_status: "Status",
      mock_status_paid: "Paid",
      mock_status_pending: "Pending",
      features_eyebrow: "Architecture",
      features_title: "Six core pillars built for production Python.",
      features_desc:
        "Every layer is engineered for predictable rendering, zero external runtime dependencies, and strict default security.",
      f1_title: "Pure JSON IR",
      f1_desc:
        "Compiles .realui declarations into a platform-agnostic JSON IR, then outputs compiled HTML/CSS paired with a lightweight, hardened client runtime.",
      f2_title: "Strict CSP & Security",
      f2_desc:
        "Strict CSP nonces with zero inline JS, automatic XSS escaping, WebSocket rate limiting and payload caps, and per-user isolated sessions.",
      f3_title: "Offline-First",
      f3_desc:
        "Variable fonts (Inter, Roboto Flex, Cascadia Mono) and SVG icons are bundled directly—works cleanly without CDNs or internet.",
      f4_title: "Native ASGI Mounting",
      f4_desc:
        "Mount directly under any prefix (root_path) inside FastAPI or Starlette via ui.asgi_app() with automatic WebSocket routing.",
      f5_title: "Built-in Design System",
      f5_desc:
        "Includes linear, real, and material presets, dark/light modes, and complete validated forms with automatic required indicators.",
      f6_title: "Official Editor Extension",
      f6_desc:
        "Syntax highlighting, contextual ghost hints, and file icons for VS Code, Cursor, and Antigravity via realui setup-editor.",
      qs_eyebrow: "30-Second Quickstart",
      qs_title: "From install to running app in three commands.",
      qs_desc:
        "Try the built-in 5-screen billing showcase or scaffold a clean frontend-only ui/ directory right away.",
      qs_s1_title: "Install Real UI",
      qs_s1_desc: "Install the lightweight Python package with zero Node.js toolchain.",
      qs_s2_title: "Launch the 5-screen demo",
      qs_s2_desc: "Explore the interactive Billing demo with the built-in live code inspector.",
      qs_s3_title: "Scaffold & Hot-Reload",
      qs_s3_desc: "Generate a modular ui/ folder and preview live edits instantaneously.",
      rm_eyebrow: "Public Roadmap",
      rm_title: "Predictable milestones, zero breaking surprises.",
      rm_desc:
        "Aligned strictly with ROADMAP.md to keep v1.0.x rock-solid while expanding primitives cleanly in v1.1.0.",
      rm_tag_current: "Current",
      rm_tag_patch: "Stabilization",
      rm_tag_next: "Next Minor",
      rm_v100_sub: "Stable feature-frozen foundation.",
      rm_v100_1: ".realui parser, validator, formatter, and Pure JSON IR",
      rm_v100_2: "Strict CSP nonces, XSS escaping & WebSocket rate limiting",
      rm_v100_3: "CLI, ASGI mounting & VS Code / Antigravity extension",
      rm_v101_sub: "Fixes only — strictly no new features.",
      rm_v101_1: "Edge-case hardening on .realui parsing and HMR reload",
      rm_v101_2: "Cross-platform terminal & preset CSS refinements",
      rm_v101_3: "100% public API and syntax stability",
      rm_v110_sub: "Backwards-compatible feature additions.",
      rm_v110_1: "Parameterized components (component name(props))",
      rm_v110_2: "Table sorting & pagination, file_input, date_picker, tooltip",
      rm_v110_3: "VS Code Marketplace & Open VSX official publishing",
    },
    fr: {
      nav_syntax: "Syntaxe",
      nav_features: "Fonctionnalités",
      nav_quickstart: "Démarrage",
      nav_roadmap: "Roadmap",
      hero_badge: "Open-Source • Apache-2.0 • Python 3.11+",
      hero_title_main: "UI déclarative pour backends Python.",
      hero_title_sub: "Écrivez en .realui, compilez vers le web.",
      hero_subtitle:
        "Zéro HTML, zéro CSS et zéro JavaScript à écrire. Real UI compile .realui en IR JSON pur puis vers le web (HTML/CSS compilés + runtime client léger sous CSP stricte), sans Node.js, sans NPM ni étape de build.",
      cta_quickstart: "Démarrer",
      cta_github: "Voir sur GitHub",
      copy_label: "Copier",
      copied_label: "Copié !",
      syntax_eyebrow: "Code vs Interface",
      syntax_title: "Des déclarations lisibles compilées vers le web.",
      syntax_desc:
        "Écrivez uniquement vos écrans .realui et vos actions async Python — zéro HTML, zéro CSS et zéro JavaScript à écrire. Real UI compile vers un IR JSON pur puis vers le web (HTML/CSS compilés + runtime client léger).",
      preview_to_light: "Aperçu clair",
      preview_to_dark: "Aperçu sombre",
      mock_invoices: "Factures",
      mock_clients: "Clients",
      mock_history: "Historique",
      mock_settings: "Paramètres",
      mock_signout: "Déconnexion",
      mock_title: "Commandes & Facturation",
      mock_view_code: "Voir le code",
      mock_new_invoice: "Nouvelle facture",
      mock_kpi_total: "Total facturé",
      mock_kpi_paid: "Payées",
      mock_kpi_pending: "En attente",
      mock_col_ref: "Réf",
      mock_col_client: "Client",
      mock_col_amount: "Montant",
      mock_col_status: "Statut",
      mock_status_paid: "Payée",
      mock_status_pending: "En attente",
      features_eyebrow: "Architecture",
      features_title: "Six piliers techniques pensés pour la production.",
      features_desc:
        "Chaque couche privilégie un rendu prévisible, zéro dépendance externe à l'exécution et une sécurité stricte par défaut.",
      f1_title: "IR JSON pur",
      f1_desc:
        "Compile les déclarations .realui en IR JSON pur agnostique, puis en HTML/CSS compilés associés à un runtime client léger et sécurisé.",
      f2_title: "CSP stricte & Sécurité",
      f2_desc:
        "Nonces CSP stricts avec zéro JS inline, échappement XSS natif, rate limiting et plafonds WebSocket, et isolation complète des sessions.",
      f3_title: "Offline-First",
      f3_desc:
        "Polices variables (Inter, Roboto Flex, Cascadia Mono) et icônes SVG embarquées — fonctionne sans CDN ni internet.",
      f4_title: "Montage ASGI natif",
      f4_desc:
        "Montage direct sous n'importe quel préfixe (root_path) dans FastAPI ou Starlette via ui.asgi_app().",
      f5_title: "Design System intégré",
      f5_desc:
        "Presets linear, real et material, modes sombre/clair et formulaires complets avec astérisques required automatiques.",
      f6_title: "Extension éditeur officielle",
      f6_desc:
        "Coloration syntaxique, repères contextuels et icônes pour VS Code, Cursor et Antigravity via realui setup-editor.",
      qs_eyebrow: "Démarrage en 30 secondes",
      qs_title: "De l'installation à l'application en trois commandes.",
      qs_desc:
        "Testez la démo Facturation à 5 écrans intégrée ou créez un dossier frontend ui/ modulaire immédiatement.",
      qs_s1_title: "Installer Real UI",
      qs_s1_desc: "Installez le package Python léger sans aucune chaîne Node.js.",
      qs_s2_title: "Lancer la démo 5 écrans",
      qs_s2_desc: "Explorez la démo Facturation interactive avec l'inspecteur de code intégré.",
      qs_s3_title: "Créer & Prévisualiser",
      qs_s3_desc: "Générez un dossier ui/ modulaire et profitez du rechargement à chaud.",
      rm_eyebrow: "Roadmap publique",
      rm_title: "Des jalons clairs, sans rupture inattendue.",
      rm_desc:
        "Strictement alignée sur ROADMAP.md pour stabiliser la v1.0.x puis enrichir v1.1.0 en toute rétrocompatibilité.",
      rm_tag_current: "Actuelle",
      rm_tag_patch: "Stabilisation",
      rm_tag_next: "Prochaine mineure",
      rm_v100_sub: "Socle stable et gelé.",
      rm_v100_1: "Parseur, validateur, formateur .realui et IR JSON pur",
      rm_v100_2: "Nonces CSP stricts, échappement XSS & rate limiting WebSocket",
      rm_v100_3: "CLI, montage ASGI et extension VS Code / Antigravity",
      rm_v101_sub: "Correctifs uniquement — zéro nouvelle fonctionnalité.",
      rm_v101_1: "Durcissement des cas limites de parsing et rechargement HMR",
      rm_v101_2: "Ajustements terminal multi-OS et CSS des presets",
      rm_v101_3: "Stabilité à 100 % des API publiques et de la syntaxe",
      rm_v110_sub: "Évolutions 100 % rétrocompatibles.",
      rm_v110_1: "Composants paramétrables (component nom(props))",
      rm_v110_2: "Tri/pagination de tableaux, file_input, date_picker, tooltip",
      rm_v110_3: "Publication officielle sur VS Code Marketplace et Open VSX",
    },
  };

  let currentLang = "en";
  let currentTheme = "dark";
  let previewTheme = "dark";
  let activeCodeTab = "realui";

  function readStorage(key, fallback) {
    try {
      const value = localStorage.getItem(key);
      return value || fallback;
    } catch {
      return fallback;
    }
  }

  function writeStorage(key, value) {
    try {
      localStorage.setItem(key, value);
    } catch {
      /* ignore if localStorage is restricted */
    }
  }

  function updatePreviewImageOrFallback() {
    const imgEl = document.getElementById("preview-screenshot");
    const mockupEl = document.getElementById("preview-mockup");
    const previewBtn = document.getElementById("preview-theme-btn");
    if (!imgEl || !mockupEl) return;

    mockupEl.dataset.previewTheme = previewTheme;
    if (previewBtn) {
      const key = previewTheme === "dark" ? "preview_to_light" : "preview_to_dark";
      previewBtn.textContent = TRANSLATIONS[currentLang][key];
    }

    const src = previewTheme === "dark" ? "./assets/demo-dark.png" : "./assets/demo-light.png";
    const probe = new Image();
    probe.onload = function () {
      imgEl.src = src;
      imgEl.classList.remove("hidden");
      mockupEl.classList.add("hidden");
    };
    probe.onerror = function () {
      imgEl.classList.add("hidden");
      mockupEl.classList.remove("hidden");
    };
    probe.src = src;
  }

  function applyTheme(theme) {
    currentTheme = theme === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = currentTheme;
    previewTheme = currentTheme;
    writeStorage(THEME_STORAGE_KEY, currentTheme);
    updatePreviewImageOrFallback();
  }

  function applyLanguage(lang) {
    currentLang = lang === "fr" ? "fr" : "en";
    document.documentElement.lang = currentLang;
    writeStorage(LANG_STORAGE_KEY, currentLang);

    const dict = TRANSLATIONS[currentLang];
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.dataset.i18n;
      if (key && Object.prototype.hasOwnProperty.call(dict, key)) {
        el.textContent = dict[key];
      }
    });

    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      const key = el.dataset.i18nTitle;
      if (key && Object.prototype.hasOwnProperty.call(dict, key)) {
        el.setAttribute("title", dict[key]);
      }
    });

    const langBtn = document.getElementById("lang-toggle");
    if (langBtn) {
      langBtn.textContent = currentLang === "en" ? "EN / FR" : "FR / EN";
    }

    const previewBtn = document.getElementById("preview-theme-btn");
    if (previewBtn) {
      const key = previewTheme === "dark" ? "preview_to_light" : "preview_to_dark";
      previewBtn.textContent = dict[key];
    }
  }

  function selectCodeTab(tabName) {
    activeCodeTab = tabName === "python" ? "python" : "realui";
    const realuiPanel = document.getElementById("code-panel-realui");
    const pythonPanel = document.getElementById("code-panel-python");
    if (realuiPanel && pythonPanel) {
      realuiPanel.classList.toggle("hidden", activeCodeTab !== "realui");
      pythonPanel.classList.toggle("hidden", activeCodeTab !== "python");
    }
    document.querySelectorAll("[data-code-tab]").forEach((btn) => {
      const active = btn.dataset.codeTab === activeCodeTab;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
  }

  function copyText(text, btn) {
    const dict = TRANSLATIONS[currentLang];
    const markCopied = () => {
      btn.textContent = dict.copied_label;
      btn.classList.add("is-copied");
      setTimeout(() => {
        btn.textContent = dict.copy_label;
        btn.classList.remove("is-copied");
      }, 1500);
    };

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(markCopied).catch(() => {});
      return;
    }

    const tmp = document.createElement("textarea");
    tmp.value = text;
    tmp.setAttribute("readonly", "");
    tmp.style.position = "fixed";
    tmp.style.opacity = "0";
    document.body.appendChild(tmp);
    tmp.select();
    try {
      document.execCommand("copy");
      markCopied();
    } catch {
      /* ignore */
    }
    tmp.remove();
  }

  function init() {
    const savedTheme = readStorage(THEME_STORAGE_KEY, "dark");
    const savedLang = readStorage(LANG_STORAGE_KEY, "en");

    applyTheme(savedTheme === "light" ? "light" : "dark");
    applyLanguage(savedLang === "fr" ? "fr" : "en");

    const themeBtn = document.getElementById("theme-toggle");
    if (themeBtn) {
      themeBtn.addEventListener("click", () => {
        applyTheme(currentTheme === "dark" ? "light" : "dark");
      });
    }

    const langBtn = document.getElementById("lang-toggle");
    if (langBtn) {
      langBtn.addEventListener("click", () => {
        applyLanguage(currentLang === "en" ? "fr" : "en");
      });
    }

    const previewBtn = document.getElementById("preview-theme-btn");
    if (previewBtn) {
      previewBtn.addEventListener("click", () => {
        previewTheme = previewTheme === "dark" ? "light" : "dark";
        updatePreviewImageOrFallback();
      });
    }

    const collapseBtn = document.getElementById("mockup-collapse-btn");
    const mockupShell = document.getElementById("preview-mockup");
    if (collapseBtn && mockupShell) {
      collapseBtn.addEventListener("click", () => {
        mockupShell.classList.toggle("is-collapsed");
      });
    }

    document.querySelectorAll("[data-code-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectCodeTab(btn.dataset.codeTab || "realui");
      });
    });

    const codeCopyBtn = document.getElementById("code-copy-btn");
    if (codeCopyBtn) {
      codeCopyBtn.addEventListener("click", () => {
        const panelId =
          activeCodeTab === "python" ? "code-panel-python" : "code-panel-realui";
        const panelEl = document.getElementById(panelId);
        const text = panelEl ? panelEl.textContent || "" : "";
        copyText(text.trim(), codeCopyBtn);
      });
    }

    document.querySelectorAll("[data-copy-text]").forEach((btn) => {
      btn.addEventListener("click", () => {
        copyText(btn.dataset.copyText || "", btn);
      });
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
