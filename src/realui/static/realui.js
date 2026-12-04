/**
 * Real UI — Moteur client universel (Protocole JSON WebSocket).
 * Indépendant du langage backend : écoute les événements utilisateur,
 * applique les patchs DOM envoyés par le serveur et gère le Hot Reload.
 */
(function () {
  "use strict";

  const scriptTag = document.currentScript;
  const isDevMode = Boolean(scriptTag && scriptTag.dataset.dev === "true");

  let socket = null;
  let hasConnectedOnce = false;
  let reconnectTimer = null;
  let serverStopped = false;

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

    switch (msg.op) {
      case "set_text":
        el.textContent = msg.value;
        break;
      case "set_value":
        el.value = msg.value;
        break;
      case "show":
        el.classList.remove("rui-hidden");
        break;
      case "hide":
        el.classList.add("rui-hidden");
        break;
      default:
        break;
    }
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
      const value = el && "value" in el ? el.value : "";
      sendJson({
        type: "value_response",
        request_id: msg.request_id,
        value: value,
      });
      return;
    }

    // Hot Reload instantané d'un fichier .realui sans perdre la session
    if (msg.type === "hmr_update") {
      const styleEl = document.getElementById("rui-styles");
      const rootEl = document.getElementById("rui-root");
      if (styleEl && typeof msg.css === "string") {
        styleEl.textContent = msg.css;
      }
      if (rootEl && typeof msg.html === "string") {
        rootEl.innerHTML = msg.html;
      }
      hideErrorOverlay();
      setDevStatus("Mis à jour", "ok");
      setTimeout(() => setDevStatus("Connecté", "ok"), 1200);
      return;
    }

    // Affichage en direct d'une erreur de syntaxe .realui ou d'une exception serveur
    if (msg.type === "hmr_error") {
      showErrorOverlay(msg.title, msg.location, msg.message);
      return;
    }

    // Arrêt volontaire demandé via la touche 'q'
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

  /** Ouvre la connexion WebSocket et gère la reconnexion automatique. */
  function connect() {
    if (serverStopped) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/_realui/ws`;

    socket = new WebSocket(wsUrl);

    socket.addEventListener("open", () => {
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }

      // Si le serveur Python vient de redémarrer, on recharge la page automatiquement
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

  // Délégation globale des clics sur tout composant ayant un attribut data-action
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-action]");
    if (!trigger) return;

    sendJson({
      type: "event",
      event: "click",
      action: trigger.dataset.action,
      target: trigger.id || "",
    });
  });

  // Lancement immédiat de la connexion WebSocket
  connect();
})();