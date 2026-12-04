/**
 * Real UI — Moteur client universel (Protocole JSON WebSocket).
 * Gère les événements (avec arg), les formulaires, le re-rendu réactif (@for/@if),
 * la navigation multi-écrans (History API) et le Hot Reload instantané.
 */
(function () {
  "use strict";

  const scriptTag = document.currentScript;
  const isDevMode = Boolean(scriptTag && scriptTag.dataset.dev === "true");

  let socket = null;
  let hasConnectedOnce = false;
  let reconnectTimer = null;
  let serverStopped = false;

  /** Lit le nom d'écran présent dans l'URL (?screen=...). */
  function getUrlScreen() {
    const params = new URLSearchParams(window.location.search);
    return params.get("screen") || "";
  }

  /** Met à jour le badge discret de statut en mode développement. */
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

  /** Affiche le panneau d'erreur en direct sans recharger la page. */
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

  /** Masque automatiquement le panneau d'erreur dès que le fichier est corrigé. */
  function hideErrorOverlay() {
    const overlay = document.getElementById("rui-error-overlay");
    if (overlay) overlay.classList.add("rui-hidden");
  }

  /** Affiche une notification toast temporaire en haut à droite. */
  function showToast(message, tone) {
    const container = document.getElementById("rui-toast-container");
    if (!container) return;

    const toast = document.createElement("div");
    toast.className = `rui-toast rui-toast-${tone || "info"}`;
    toast.textContent = message; // Protection XSS : jamais innerHTML
    container.appendChild(toast);

    setTimeout(() => {
      toast.remove();
    }, 3200);
  }

  /** Applique une instruction de patch DOM reçue du serveur. */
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

  /** Remplace le contenu de l'écran actif et sa feuille de styles. */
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

  /** Envoie un objet JSON au serveur si la connexion WebSocket est ouverte. */
  function sendJson(payload) {
    if (socket && socket.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(payload));
    }
  }

  /** Traite chaque message JSON reçu depuis le serveur via WebSocket. */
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

    // Re-rendu réactif suite à session.render() ou ui.broadcast_render()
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

  /** Ouvre la connexion WebSocket avec l'écran initial de l'URL et gère la reconnexion. */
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

  // Délégation globale des clics : actions Python (avec arg) et navigation directe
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