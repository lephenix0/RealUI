/**
 * Real UI — Moteur client universel (Protocole JSON WebSocket).
 * Gère les événements, formulaires, re-rendus (@for/@if), navigation,
 * thèmes dynamiques, effet Ripple Material et Hot Reload instantané.
 */
(function () {
  "use strict";

  const scriptTag = document.currentScript;
  const isDevMode = Boolean(scriptTag && scriptTag.dataset.dev === "true");

  let socket = null;
  let hasConnectedOnce = false;
  let reconnectTimer = null;
  let serverStopped = false;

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
  }

  function applyPatch(msg) {
    const el = document.getElementById(msg.target);
    if (!el) return;

    const visibilityTarget = el.closest(".rui-checkbox") || el;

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
      setDevStatus("Arrêté", "err");
      window.close();
      showErrorOverlay(
        "REAL UI ARRÊTÉ",
        "La session de développement a été fermée (touche 'q').",
        "Vous pouvez fermer cet onglet ou relancer 'realui run' dans votre terminal."
      );
    }
  }

  function connect() {
    if (serverStopped) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const currentScreen = getUrlScreen();
    const query = currentScreen ? `?screen=${encodeURIComponent(currentScreen)}` : "";
    const wsUrl = `${protocol}//${window.location.host}/_realui/ws${query}`;

    socket = new WebSocket(wsUrl);

    socket.addEventListener("open", () => {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }

      if (hasConnectedOnce && isDevMode) {
        window.location.reload();
        return;
      }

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
      if (serverStopped) return;
      setDevStatus("Rechargement...", "warn");
      reconnectTimer = setTimeout(connect, 300);
    });

    socket.addEventListener("error", () => {
      if (socket) socket.close();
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

  // Délégation globale des clics : actions Python et navigation
  document.addEventListener("click", (event) => {
    const actionEl = event.target.closest("[data-action]");
    if (actionEl) {
      sendJson({
        type: "event",
        event: "click",
        action: actionEl.dataset.action,
        target: actionEl.id || "",
        arg: actionEl.dataset.arg || "",
      });
      return;
    }

    const navEl = event.target.closest("[data-navigate]");
    if (navEl) {
      sendJson({
        type: "navigate",
        screen: navEl.dataset.navigate,
        push_history: true,
      });
    }
  });

  window.addEventListener("popstate", () => {
    sendJson({
      type: "navigate",
      screen: getUrlScreen(),
      push_history: false,
    });
  });

  connect();
})();