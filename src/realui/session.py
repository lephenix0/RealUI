from __future__ import annotations

import asyncio
import uuid
from typing import Any

from starlette.websockets import WebSocket


class Session:
    """
    Représente une connexion utilisateur isolée (un onglet navigateur).
    Toutes les méthodes manipulent uniquement le DOM de cet utilisateur.
    """

    def __init__(self, websocket: WebSocket) -> None:
        self.id: str = uuid.uuid4().hex[:12]
        self._ws: WebSocket = websocket
        # Dictionnaire de stockage libre par utilisateur (ex: session.state["user"])
        self.state: dict[str, Any] = {}
        # Requêtes en attente de réponse du navigateur (ex: get_value)
        self._pending: dict[str, asyncio.Future[Any]] = {}

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Envoie un message conforme au protocole JSON Real UI vers ce client."""
        await self._ws.send_json(payload)

    async def update(
        self,
        target_id: str,
        *,
        text: str | None = None,
        value: str | None = None,
    ) -> None:
        """Met à jour le texte ou la valeur d'un composant ciblé par son id."""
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
            await self.send_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_value",
                    "value": str(value),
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

    async def get_value(self, target_id: str, timeout: float = 3.0) -> str:
        """
        Demande au navigateur la valeur actuelle d'un champ (input, select, textarea)
        et attend la réponse de manière asynchrone sans bloquer les autres utilisateurs.
        """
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
            return "" if result is None else str(result)
        finally:
            self._pending.pop(request_id, None)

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
    """Registre central de toutes les sessions WebSocket actives."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    @property
    def count(self) -> int:
        """Retourne le nombre d'utilisateurs actuellement connectés."""
        return len(self._sessions)

    def add(self, session: Session) -> None:
        """Enregistre une nouvelle session connectée."""
        self._sessions[session.id] = session

    def remove(self, session: Session) -> None:
        """Retire une session déconnectée et libère ses tâches en attente."""
        session.cancel_pending()
        self._sessions.pop(session.id, None)

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        """Envoie un message JSON à l'ensemble des sessions connectées."""
        disconnected: list[Session] = []
        for session in list(self._sessions.values()):
            try:
                await session.send_json(payload)
            except Exception:
                disconnected.append(session)
        for session in disconnected:
            self.remove(session)