/**
 * Real UI — Moteur client universel (Protocole JSON WebSocket).
 * Gère les événements, formulaires, re-rendus (@for/@if), navigation,
 * thèmes dynamiques, effet Ripple Material et Hot Reload instantané.
 */
(function () {
  "use strict";

  const scriptTag = document.currentScript;
  const isDevMode = Boolean(scriptTag && scriptTag.dataset.dev === "true");
  const BASE_PATH = (
    (document.body && document.body.dataset.basePath) ||
    ""
  ).replace(/\/+$/, "");
  const SESSION_TOKEN_KEY = "rui-session-token";
  const SIDEBAR_COLLAPSED_KEY = "realui:sidebar-collapsed";
  const BACKOFF_STEPS_MS = [500, 1000, 2000, 4000, 5000];

  let socket = null;
  let hasConnectedOnce = false;
  let wasDisconnected = false;
  let reconnectAttempt = 0;
  let reconnectTimer = null;
  let serverStopped = false;

  function getStoredSessionToken() {
    try {
      return sessionStorage.getItem(SESSION_TOKEN_KEY) || "";
    } catch {
      return "";
    }
  }

  function saveSessionToken(token) {
    if (!token) return;
    try {
      sessionStorage.setItem(SESSION_TOKEN_KEY, token);
    } catch {
      /* ignore si sessionStorage est indisponible */
    }
  }

  function showOfflineBanner(message) {
    const banner = document.getElementById("rui-offline-banner");
    const textEl = document.getElementById("rui-offline-text");
    if (textEl && message) {
      textEl.textContent = message;
    }
    if (banner) {
      banner.classList.remove("rui-hidden");
    }
  }

  function hideOfflineBanner() {
    const banner = document.getElementById("rui-offline-banner");
    if (banner) {
      banner.classList.add("rui-hidden");
    }
  }

  function getUrlScreen() {
    const params = new URLSearchParams(window.location.search);
    return params.get("screen") || "";
  }

  function setDevStatus(label, state) {
    if (!isDevMode) return;
    const dot = document.getElementById("rui-dev-dot");
    const text = document.getElementById("rui-dev-label");
    if (!dot || !text) return;

    text.textContent = label;
    dot.className = "rui-dot";
    if (state === "warn") dot.classList.add("rui-dot-warn");
    if (state === "err") dot.classList.add("rui-dot-err");
  }

  function showErrorOverlay(title, location, message) {
    const overlay = document.getElementById("rui-error-overlay");
    if (!overlay) return;

    const tagEl = document.getElementById("rui-error-tag");
    const locEl = document.getElementById("rui-error-loc");
    const msgEl = document.getElementById("rui-error-msg");

    if (tagEl) tagEl.textContent = title || "REAL UI ERROR";
    if (locEl) locEl.textContent = location || "";
    if (msgEl) msgEl.textContent = message || "";

    overlay.classList.remove("rui-hidden");
    setDevStatus("Erreur", "err");
  }

  function hideErrorOverlay() {
    const overlay = document.getElementById("rui-error-overlay");
    if (overlay) overlay.classList.add("rui-hidden");
  }

  function showToast(message, tone) {
    const container = document.getElementById("rui-toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `rui-toast rui-toast-${tone || "info"}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
      toast.remove();
    }, 3200);
  }

  /** Détermine si le thème visuel effectif du navigateur est sombre. */
  function isEffectiveDarkTheme() {
    const active = document.documentElement.dataset.theme;
    if (active === "dark") return true;
    if (active === "light") return false;
    return (
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-color-scheme: dark)").matches
    );
  }

  /** Synchronise l'icône Soleil/Lune et l'interrupteur des entrées `toggle_theme`. */
  function syncThemeToggles() {
    const dark = isEffectiveDarkTheme();
    document
      .querySelectorAll('.rui-nav-item-toggle[data-action="toggle_theme"]')
      .forEach((btn) => {
        btn.classList.toggle("is-checked", dark);
        btn.setAttribute("aria-pressed", dark ? "true" : "false");
      });
  }

  /** Applique le mode clair/sombre/auto et le mémorise dans localStorage. */
  function applyThemeMode(mode) {
    const root = document.documentElement;
    if (mode === "light" || mode === "dark") {
      root.dataset.theme = mode;
      try {
        localStorage.setItem("rui-theme", mode);
      } catch {
        /* ignore si le stockage local est bloqué */
      }
    } else {
      root.dataset.theme = root.dataset.themeMode || "auto";
      try {
        localStorage.removeItem("rui-theme");
      } catch {
        /* ignore */
      }
    }
    syncThemeToggles();
  }

  /** Met à jour le preset et la densité sur <html> lors d'un Hot Reload .realui. */
  function applyThemeMeta(theme) {
    if (!theme) return;
    const root = document.documentElement;
    if (theme.preset) root.dataset.preset = theme.preset;
    if (theme.density) root.dataset.density = theme.density;
    if (theme.mode) {
      root.dataset.themeMode = theme.mode;
      let saved = null;
      try {
        saved = localStorage.getItem("rui-theme");
      } catch {
        saved = null;
      }
      if (saved !== "light" && saved !== "dark") {
        root.dataset.theme = theme.mode;
      }
    }
    syncThemeToggles();
  }

  function applyPatch(msg) {
    const el = document.getElementById(msg.target);
    if (!el) return;

    const visibilityTarget =
      el.closest(".rui-check, .rui-checkbox, .rui-switch, .rui-field") || el;

    switch (msg.op) {
      case "set_text":
        el.textContent = msg.value;
        break;
      case "set_value":
        el.value = msg.value;
        break;
      case "set_checked":
        el.checked = Boolean(msg.value);
        break;
      case "show":
        visibilityTarget.classList.remove("rui-hidden");
        break;
      case "hide":
        visibilityTarget.classList.add("rui-hidden");
        break;
      default:
        break;
    }
  }

  function renderScreen(html, css) {
    const styleEl = document.getElementById("rui-styles");
    const rootEl = document.getElementById("rui-root");
    if (styleEl && typeof css === "string") {
      styleEl.textContent = css;
    }
    if (rootEl && typeof html === "string") {
      rootEl.innerHTML = html;
    }
    applySidebarCollapsedState();
    syncThemeToggles();
    hideErrorOverlay();
  }

  function sendJson(payload) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(payload));
    }
  }

  function handleMessage(rawData) {
    let msg;
    try {
      msg = JSON.parse(rawData);
    } catch {
      return;
    }

    if (msg.type === "session_ready") {
      if (typeof msg.token === "string") {
        saveSessionToken(msg.token);
      }
      if (isDevMode && wasDisconnected && msg.resumed === false) {
        window.location.reload();
        return;
      }
      if (wasDisconnected) {
        wasDisconnected = false;
        reconnectAttempt = 0;
        hideOfflineBanner();
        showToast("Connexion rétablie.", "success");
      }
      return;
    }

    if (msg.type === "patch") {
      applyPatch(msg);
      return;
    }

    if (msg.type === "notify") {
      showToast(msg.message, msg.tone);
      return;
    }

    if (msg.type === "set_theme") {
      applyThemeMode(msg.mode);
      return;
    }

    if (msg.type === "get_value") {
      const el = document.getElementById(msg.target);
      let value = "";
      if (el) {
        if (el.type === "checkbox") {
          value = Boolean(el.checked);
        } else if ("value" in el) {
          value = el.value;
        }
      }
      sendJson({
        type: "value_response",
        request_id: msg.request_id,
        value: value,
      });
      return;
    }

    if (msg.type === "render") {
      if (msg.theme) applyThemeMeta(msg.theme);
      renderScreen(msg.html, msg.css);
      return;
    }

    if (msg.type === "navigate") {
      renderScreen(msg.html, msg.css);
      if (msg.push_history) {
        const nextUrl = msg.is_default
          ? window.location.pathname
          : `${window.location.pathname}?screen=${encodeURIComponent(msg.screen)}`;
        window.history.pushState({ screen: msg.screen }, "", nextUrl);
      }
      window.scrollTo({ top: 0, behavior: "instant" });
      return;
    }

    if (msg.type === "hmr_update") {
      applyThemeMeta(msg.theme);
      renderScreen(msg.html, msg.css);
      setDevStatus("Mis à jour", "ok");
      setTimeout(() => setDevStatus("Connecté", "ok"), 1200);
      return;
    }

    if (msg.type === "hmr_error") {
      showErrorOverlay(msg.title, msg.location, msg.message);
      return;
    }

    if (msg.type === "shutdown") {
      serverStopped = true;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      hideOfflineBanner();
      setDevStatus("Arrêté", "err");
      window.close();
      showErrorOverlay(
        "REAL UI ARRÊTÉ",
        "La session de développement a été fermée (touche 'q').",
        "Vous pouvez fermer cet onglet ou relancer 'realui run' dans votre terminal."
      );
    }
  }

  function scheduleReconnect() {
    if (serverStopped || reconnectTimer) return;
    const stepIndex = Math.min(reconnectAttempt, BACKOFF_STEPS_MS.length - 1);
    const delayMs = BACKOFF_STEPS_MS[stepIndex];
    reconnectAttempt += 1;

    const secondsText = delayMs >= 1000 ? `${delayMs / 1000} s` : `${delayMs} ms`;
    showOfflineBanner(`Connexion interrompue — reconnexion dans ${secondsText}...`);
    setDevStatus("Reconnexion...", "warn");

    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, delayMs);
  }

  function connect() {
    if (serverStopped) return;
    if (
      socket &&
      (socket.readyState === WebSocket.OPEN ||
        socket.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const params = new URLSearchParams();
    const currentScreen = getUrlScreen();
    if (currentScreen) params.set("screen", currentScreen);
    const storedToken = getStoredSessionToken();
    if (storedToken) params.set("token", storedToken);
    const queryStr = params.toString();
    const wsUrl = `${protocol}//${window.location.host}${BASE_PATH}/ws${
      queryStr ? `?${queryStr}` : ""
    }`;

    socket = new WebSocket(wsUrl);

    socket.addEventListener("open", () => {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      reconnectAttempt = 0;
      hasConnectedOnce = true;

      const overlay = document.getElementById("rui-error-overlay");
      const hasInitialError = Boolean(
        overlay && !overlay.classList.contains("rui-hidden")
      );
      setDevStatus(
        hasInitialError ? "Erreur" : "Connecté",
        hasInitialError ? "err" : "ok"
      );
    });

    socket.addEventListener("message", (event) => {
      handleMessage(event.data);
    });

    socket.addEventListener("close", () => {
      socket = null;
      if (serverStopped) return;
      // Ne jamais vider #rui-root en cas de coupure : l'interface reste visible
      if (hasConnectedOnce || navigator.onLine === false) {
        wasDisconnected = true;
      }
      scheduleReconnect();
    });

    socket.addEventListener("error", () => {
      if (serverStopped) return;
      if (hasConnectedOnce || navigator.onLine === false) {
        wasDisconnected = true;
        showOfflineBanner("Connexion interrompue — reconnexion automatique...");
      }
      if (socket && socket.readyState !== WebSocket.CLOSED) {
        socket.close();
      }
    });
  }

  // Effet Ripple Material Design 3 au toucher/clic (respecte prefers-reduced-motion)
  document.addEventListener("pointerdown", (event) => {
    if (document.documentElement.dataset.preset !== "material") return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const btn = event.target.closest(".rui-btn");
    if (!btn) return;

    const rect = btn.getBoundingClientRect();
    const size = Math.max(rect.width, rect.height);
    const ripple = document.createElement("span");
    ripple.className = "rui-ripple";
    ripple.style.width = `${size}px`;
    ripple.style.height = `${size}px`;
    ripple.style.left = `${event.clientX - rect.left - size / 2}px`;
    ripple.style.top = `${event.clientY - rect.top - size / 2}px`;
    btn.appendChild(ripple);

    const cleanup = () => ripple.remove();
    ripple.addEventListener("animationend", cleanup, { once: true });
    setTimeout(cleanup, 600);
  });

  function ensureConnectedForInteraction() {
    if (socket && socket.readyState === WebSocket.OPEN) {
      return true;
    }
    wasDisconnected = true;
    showOfflineBanner("Hors-ligne — reconnexion automatique...");
    showToast("Hors-ligne : reconnexion en cours...", "error");
    if (!reconnectTimer) {
      connect();
    }
    return false;
  }

  /** Lit l'état mémorisé de repli de la barre latérale. */
  function isSidebarCollapsed() {
    try {
      return sessionStorage.getItem(SIDEBAR_COLLAPSED_KEY) === "1";
    } catch {
      return false;
    }
  }

  /** Applique la classe de repli sur `.rui-shell` et met à jour les attributs ARIA. */
  function applySidebarCollapsedState() {
    const collapsed = isSidebarCollapsed();
    document.querySelectorAll(".rui-shell").forEach((shell) => {
      const collapsibleSidebar = shell.querySelector(
        '.rui-sidebar[data-collapsible="true"]'
      );
      shell.classList.toggle(
        "is-sidebar-collapsed",
        Boolean(collapsibleSidebar && collapsed)
      );
    });
    document.querySelectorAll('[data-rui-toggle-sidebar="1"]').forEach((btn) => {
      btn.setAttribute("aria-expanded", collapsed ? "false" : "true");
      btn.setAttribute(
        "aria-label",
        collapsed ? "Déplier la barre latérale" : "Replier la barre latérale"
      );
    });
  }

  /** Ferme ou bascule le tiroir de barre latérale sur écran mobile. */
  function setSidebarMobileOpen(isOpen) {
    const sidebar = document.querySelector("[data-rui-sidebar]");
    const backdrop = document.querySelector("[data-rui-sidebar-backdrop]");
    if (sidebar) sidebar.classList.toggle("is-open", isOpen);
    if (backdrop) backdrop.classList.toggle("is-open", isOpen);
  }

  /** Ferme une modale via l'action serveur si connectée, ou localement en repli. */
  function closeModalBackdrop(backdrop) {
    if (!backdrop) return;
    const closeAction = backdrop.dataset.modalCloseAction;
    if (closeAction && socket && socket.readyState === WebSocket.OPEN) {
      sendJson({
        type: "event",
        event: "click",
        action: closeAction,
        target: backdrop.dataset.ruiModal || "",
        arg: "",
      });
      return;
    }
    backdrop.remove();
  }

  // Délégation globale des clics : sidebar pliable/mobile, onglets, modales, actions et navigation
  document.addEventListener("click", (event) => {
    const desktopCollapseBtn = event.target.closest('[data-rui-toggle-sidebar="1"]');
    if (desktopCollapseBtn) {
      const nextCollapsed = !isSidebarCollapsed();
      try {
        sessionStorage.setItem(SIDEBAR_COLLAPSED_KEY, nextCollapsed ? "1" : "0");
      } catch {
        /* ignore si sessionStorage est indisponible */
      }
      applySidebarCollapsedState();
      return;
    }

    const sidebarToggle = event.target.closest("[data-rui-sidebar-toggle]");
    if (sidebarToggle) {
      const sidebar = document.querySelector("[data-rui-sidebar]");
      const nextOpen = !(sidebar && sidebar.classList.contains("is-open"));
      setSidebarMobileOpen(nextOpen);
      return;
    }

    if (event.target.matches("[data-rui-sidebar-backdrop]")) {
      setSidebarMobileOpen(false);
      return;
    }

    // Bascule instantanée des onglets côté client + notification serveur optionnelle
    const tabTrigger = event.target.closest("[data-rui-tab-trigger]");
    if (tabTrigger) {
      const tabsContainer = tabTrigger.closest("[data-rui-tabs]");
      const tabId = tabTrigger.dataset.ruiTabTrigger || "";
      if (tabsContainer && tabId) {
        const tablist = tabsContainer.querySelector(":scope > .rui-tablist");
        const panelsWrap = tabsContainer.querySelector(":scope > .rui-tab-panels");
        if (tablist) {
          tablist.querySelectorAll(":scope > [data-rui-tab-trigger]").forEach((btn) => {
            const active = btn.dataset.ruiTabTrigger === tabId;
            btn.classList.toggle("is-active", active);
            btn.setAttribute("aria-selected", active ? "true" : "false");
          });
        }
        if (panelsWrap) {
          panelsWrap.querySelectorAll(":scope > [data-rui-tab-panel]").forEach((panel) => {
            const active = panel.dataset.ruiTabPanel === tabId;
            panel.classList.toggle("rui-hidden", !active);
          });
        }
        const tabsAction = tabsContainer.dataset.tabsAction;
        if (tabsAction && socket && socket.readyState === WebSocket.OPEN) {
          sendJson({
            type: "event",
            event: "click",
            action: tabsAction,
            target: tabsContainer.id || "",
            arg: tabId,
          });
        }
      }
      return;
    }

    // Fermeture d'une modale par clic direct sur le fond sombre
    if (event.target.matches("[data-rui-modal]")) {
      closeModalBackdrop(event.target);
      return;
    }

    // Fermeture d'une modale par son bouton croix lorsque hors-ligne ou sans action serveur
    const modalCloseBtn = event.target.closest("[data-rui-modal-close]");
    if (modalCloseBtn && !modalCloseBtn.dataset.action) {
      closeModalBackdrop(modalCloseBtn.closest("[data-rui-modal]"));
      return;
    }

    // Copie d'un bloc `code` dans le presse-papiers sans violation CSP
    const copyCodeBtn = event.target.closest('[data-rui-copy-code="1"]');
    if (copyCodeBtn) {
      const block = copyCodeBtn.closest(".rui-code-block");
      const codeEl = block ? block.querySelector("code") : null;
      const codeText = codeEl ? codeEl.textContent || "" : "";
      const markCopied = () => {
        copyCodeBtn.textContent = "Copié";
        copyCodeBtn.classList.add("is-copied");
        setTimeout(() => {
          copyCodeBtn.textContent = "Copier";
          copyCodeBtn.classList.remove("is-copied");
        }, 1500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(codeText).then(markCopied).catch(() => {});
      } else {
        const tmp = document.createElement("textarea");
        tmp.value = codeText;
        tmp.setAttribute("readonly", "");
        tmp.style.position = "fixed";
        tmp.style.opacity = "0";
        document.body.appendChild(tmp);
        tmp.select();
        try {
          document.execCommand("copy");
          markCopied();
        } catch {
          /* ignore si le presse-papiers est bloqué */
        }
        tmp.remove();
      }
      return;
    }

    const actionEl = event.target.closest("[data-action]");
    if (actionEl && !actionEl.matches("form[data-rui-form]")) {
      if (!ensureConnectedForInteraction()) return;
      let arg = actionEl.dataset.arg || "";
      if (actionEl.dataset.action === "toggle_theme" && !arg) {
        arg = isEffectiveDarkTheme() ? "light" : "dark";
      }
      sendJson({
        type: "event",
        event: "click",
        action: actionEl.dataset.action,
        target: actionEl.id || "",
        arg: arg,
      });
      return;
    }

    const navEl = event.target.closest("[data-navigate]");
    if (navEl) {
      setSidebarMobileOpen(false);
      if (!ensureConnectedForInteraction()) return;
      sendJson({
        type: "navigate",
        screen: navEl.dataset.navigate,
        push_history: true,
      });
    }
  });

  // Soumission groupée des formulaires `form[data-rui-form="1"]` en un seul message WS
  document.addEventListener("submit", (event) => {
    const form = event.target.closest('form[data-rui-form="1"]');
    if (!form) return;
    event.preventDefault();

    const formAction = form.dataset.action || "";
    if (!formAction) return;
    if (!ensureConnectedForInteraction()) return;

    const collectedValues = {};
    form.querySelectorAll("[data-input-id]").forEach((fieldEl) => {
      const key = fieldEl.dataset.inputId;
      if (!key) return;
      if (fieldEl.type === "checkbox") {
        collectedValues[key] = Boolean(fieldEl.checked);
      } else {
        collectedValues[key] = fieldEl.value;
      }
    });

    sendJson({
      type: "event",
      event: "submit",
      action: formAction,
      target: form.id || "",
      values: collectedValues,
    });
  });

  // Synchronisation immédiate des changements sur `select`, `checkbox` et `switch`
  document.addEventListener("change", (event) => {
    const el = event.target.closest(
      'select[data-input-id], input[type="checkbox"][data-input-id]'
    );
    if (!el) return;

    const inputId = el.dataset.inputId || "";
    if (!inputId) return;
    const val = el.type === "checkbox" ? Boolean(el.checked) : el.value;

    if (socket && socket.readyState === WebSocket.OPEN) {
      sendJson({
        type: "input",
        target: inputId,
        value: val,
      });
    }

    const changeAction = el.dataset.changeAction;
    if (changeAction) {
      if (!ensureConnectedForInteraction()) return;
      sendJson({
        type: "event",
        event: "change",
        action: changeAction,
        target: inputId,
        arg: val,
      });
    }
  });

  // Fermeture de la modale active avec la touche Échap (Escape)
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const modals = document.querySelectorAll("[data-rui-modal]:not(.rui-hidden)");
    if (!modals.length) return;
    closeModalBackdrop(modals[modals.length - 1]);
  });

  window.addEventListener("offline", () => {
    if (serverStopped) return;
    wasDisconnected = true;
    showOfflineBanner("Réseau indisponible — en attente de reconnexion...");
    setDevStatus("Hors-ligne", "warn");
  });

  window.addEventListener("online", () => {
    if (serverStopped) return;
    reconnectAttempt = 0;
    if (reconnectTimer) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      showOfflineBanner("Réseau rétabli — reconnexion en cours...");
      connect();
    }
  });

  window.addEventListener("popstate", () => {
    sendJson({
      type: "navigate",
      screen: getUrlScreen(),
      push_history: false,
    });
  });

  applySidebarCollapsedState();
  syncThemeToggles();
  connect();
})();