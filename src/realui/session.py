from __future__ import annotations

import asyncio
import hmac
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from starlette.websockets import WebSocket

NavigateCallback = Callable[[str, bool], Awaitable[None]]
RenderCallback = Callable[[], Awaitable[None]]


class Session:
    """
    Représente une connexion utilisateur isolée (un onglet navigateur).
    Gère son écran actif, son état privé, ses formulaires, sa navigation et son re-rendu.
    """

    def __init__(
        self,
        websocket: WebSocket,
        *,
        initial_screen: str | None = None,
        navigate_callback: NavigateCallback | None = None,
        render_callback: RenderCallback | None = None,
    ) -> None:
        self.id: str = uuid.uuid4().hex[:12]
        self.token: str = secrets.token_urlsafe(32)
        self._ws: WebSocket | None = websocket
        self.disconnected_at: float | None = None
        self.current_screen: str | None = initial_screen
        self._navigate_cb: NavigateCallback | None = navigate_callback
        self._render_cb: RenderCallback | None = render_callback
        # Argument transmis par le bouton cliqué (ex: arg="{task.id}")
        self.arg: str = ""
        # Stockage libre par utilisateur (fusionné avec ui.state lors du rendu)
        self.state: dict[str, Any] = {}
        # Dernières valeurs de champs synchronisées (messages `input` ou soumissions `form`)
        self.values: dict[str, Any] = {}
        # Copie des champs soumis lors de la dernière soumission groupée de formulaire
        self.form_data: dict[str, Any] = {}
        # Requêtes asynchrones en attente de réponse du client (ex: get_value)
        self._pending: dict[str, asyncio.Future[Any]] = {}

    @property
    def is_connected(self) -> bool:
        """Indique si la session possède actuellement un WebSocket actif."""
        return self._ws is not None and self.disconnected_at is None

    def attach_websocket(self, websocket: WebSocket) -> None:
        """Rattache un nouveau WebSocket lors d'une reprise de session."""
        self.cancel_pending()
        self._ws = websocket
        self.disconnected_at = None

    def detach_websocket(
        self,
        *,
        websocket: WebSocket | None = None,
        disconnected_at: float | None = None,
    ) -> bool:
        """Détache le WebSocket courant sans perdre l'état de session pour la reprise."""
        if websocket is not None and self._ws is not websocket:
            return False
        self.cancel_pending()
        self._ws = None
        self.disconnected_at = (
            time.monotonic() if disconnected_at is None else disconnected_at
        )
        return True

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Envoie un message conforme au protocole JSON Real UI vers cet utilisateur."""
        if self._ws is None:
            raise RuntimeError("WebSocket détaché pour cette session.")
        await self._ws.send_json(payload)

    async def render(self) -> None:
        """Recompile et rafraîchit l'écran actif de cet utilisateur avec ses données à jour."""
        if self._render_cb is None:
            raise RuntimeError("Rendu dynamique non initialisé pour cette session.")
        await self._render_cb()

    async def set(self, **kwargs: Any) -> None:
        """Met à jour une ou plusieurs variables de session.state puis rafraîchit l'écran."""
        self.state.update(kwargs)
        await self.render()

    async def navigate(self, screen_name: str) -> None:
        """Bascule cet utilisateur vers un autre écran et synchronise l'URL du navigateur."""
        if self._navigate_cb is None:
            raise RuntimeError("Navigation non initialisée pour cette session.")
        await self._navigate_cb(screen_name, True)

    async def update(
        self,
        target_id: str,
        *,
        text: str | None = None,
        value: str | None = None,
        checked: bool | None = None,
    ) -> None:
        """Met à jour le texte, la valeur ou l'état coché d'un composant ciblé par son id."""
        if text is not None:
            await self.send_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_text",
                    "value": str(text),
                }
            )
        if value is not None:
            self.values[target_id] = str(value)
            await self.send_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_value",
                    "value": str(value),
                }
            )
        if checked is not None:
            self.values[target_id] = bool(checked)
            await self.send_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_checked",
                    "value": bool(checked),
                }
            )

    async def show(self, target_id: str) -> None:
        """Affiche un composant précédemment masqué."""
        await self.send_json({"type": "patch", "target": target_id, "op": "show"})

    async def hide(self, target_id: str) -> None:
        """Masque un composant sans le supprimer du DOM."""
        await self.send_json({"type": "patch", "target": target_id, "op": "hide"})

    async def notify(self, message: str, tone: str = "info") -> None:
        """Affiche une notification toast temporaire (info, success, error)."""
        await self.send_json(
            {
                "type": "notify",
                "message": str(message),
                "tone": tone,
            }
        
        )

    async def set_theme(self, mode: str) -> None:
        """
        Bascule dynamiquement le thème de cet utilisateur ('light', 'dark' ou 'auto')
        et mémorise son choix dans le navigateur.
        """
        if mode not in ("light", "dark", "auto"):
            raise ValueError("Mode de thème invalide : utilisez 'light', 'dark' ou 'auto'.")
        self.state["theme_mode"] = mode
        await self.send_json({"type": "set_theme", "mode": mode})

    @staticmethod
    def _normalize_field_value(value: Any) -> Any:
        """Conserve les booléens intacts (`checkbox`/`switch`) et convertit le reste en chaîne."""
        if isinstance(value, bool):
            return value
        return "" if value is None else str(value)

    def set_input_value(self, target_id: str, value: Any) -> None:
        """Enregistre en session une valeur reçue depuis un contrôle (`input`, `select`, `checkbox`, `switch`)."""
        self.values[target_id] = self._normalize_field_value(value)

    def apply_form_values(self, values: dict[str, Any]) -> None:
        """Enregistre les champs d'une soumission groupée dans `form_data` et `values`."""
        normalized = {
            str(k): self._normalize_field_value(v) for k, v in values.items()
        }
        self.form_data = dict(normalized)
        self.values.update(normalized)

    def clear_form_data(self) -> None:
        """Réinitialise `form_data` avant une action qui ne provient pas d'un formulaire."""
        self.form_data = {}

    def get_bool(self, target_id: str, default: bool = False) -> bool:
        """Lit un champ booléen (`checkbox`/`switch`) depuis `form_data` puis `values`."""
        if target_id in self.form_data:
            raw = self.form_data[target_id]
        elif target_id in self.values:
            raw = self.values[target_id]
        else:
            return default

        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            lowered = raw.strip().lower()
            if lowered in ("true", "1", "yes", "on"):
                return True
            if lowered in ("false", "0", "no", "off", "", "none", "null"):
                return False
        return bool(raw)

    async def get_value(self, target_id: str, timeout: float = 3.0) -> Any:
        """
        Lit la valeur d'un champ (`bool` pour checkbox/switch, `str` pour input/select/textarea).
        Utilise immédiatement la valeur synchronisée par soumission `form` ou `change` si disponible,
        sinon interroge le client via WebSocket.
        """
        if target_id in self.form_data:
            return self.form_data[target_id]
        if target_id in self.values:
            return self.values[target_id]

        request_id = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self._pending[request_id] = future

        await self.send_json(
            {
                "type": "get_value",
                "request_id": request_id,
                "target": target_id,
            }
        )

        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return self._normalize_field_value(result)
        finally:
            self._pending.pop(request_id, None)

    async def get_values(self, *target_ids: str) -> dict[str, Any]:
        """Lit plusieurs champs de formulaire en parallèle et retourne un dict {id: valeur}."""
        results = await asyncio.gather(*(self.get_value(tid) for tid in target_ids))
        return dict(zip(target_ids, results, strict=True))

    def resolve_request(self, request_id: str, value: Any) -> None:
        """Complète une requête en attente lorsqu'une réponse arrive du client."""
        future = self._pending.get(request_id)
        if future is not None and not future.done():
            future.set_result(value)

    def cancel_pending(self) -> None:
        """Annule proprement toutes les requêtes en cours lors d'une déconnexion."""
        for future in self._pending.values():
            if not future.done():
                future.cancel()
        self._pending.clear()


class SessionManager:
    """Registre central des sessions WebSocket actives et des sessions en attente de reprise."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    @property
    def count(self) -> int:
        """Retourne le nombre d'utilisateurs actuellement connectés."""
        return len(self.all_sessions())

    @property
    def total_count(self) -> int:
        """Retourne le nombre total de sessions en mémoire (connectées ou reprenables)."""
        return len(self._sessions)

    def all_sessions(self) -> list[Session]:
        """Retourne un instantané des sessions actuellement connectées."""
        return [session for session in self._sessions.values() if session.is_connected]

    def add(self, session: Session) -> None:
        """Enregistre une nouvelle session connectée."""
        self._sessions[session.id] = session

    def detach(
        self,
        session: Session,
        *,
        websocket: WebSocket | None = None,
        now: float | None = None,
    ) -> bool:
        """Détache le socket d'une session tout en la conservant reprenable jusqu'au TTL."""
        return session.detach_websocket(websocket=websocket, disconnected_at=now)

    def remove(self, session: Session) -> None:
        """Supprime définitivement une session et libère ses tâches en attente."""
        session.cancel_pending()
        session._ws = None
        self._sessions.pop(session.id, None)

    def resume_session(
        self,
        token: str,
        *,
        ttl_seconds: float | None = None,
        now: float | None = None,
    ) -> Session | None:
        """Recherche une session existante par son jeton secret en comparaison temps constant."""
        if not token:
            return None
        current = time.monotonic() if now is None else now
        for session in list(self._sessions.values()):
            if hmac.compare_digest(session.token, token):
                if (
                    ttl_seconds is not None
                    and session.disconnected_at is not None
                    and (current - session.disconnected_at) >= ttl_seconds
                ):
                    return None
                return session
        return None

    def purge_expired(
        self, ttl_seconds: float, *, now: float | None = None
    ) -> list[str]:
        """Supprime définitivement les sessions déconnectées au-delà du TTL configuré."""
        current = time.monotonic() if now is None else now
        expired_ids: list[str] = []
        for session_id, session in list(self._sessions.items()):
            if (
                session.disconnected_at is not None
                and (current - session.disconnected_at) >= ttl_seconds
            ):
                expired_ids.append(session_id)
                self.remove(session)
        return expired_ids

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        """Envoie un message JSON à l'ensemble des sessions connectées."""
        disconnected: list[Session] = []
        for session in self.all_sessions():
            try:
                await session.send_json(payload)
            except Exception:
                disconnected.append(session)
        for session in disconnected:
            self.detach(session)