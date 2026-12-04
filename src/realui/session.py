from __future__ import annotations

import asyncio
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
        self._ws: WebSocket = websocket
        self.current_screen: str | None = initial_screen
        self._navigate_cb: NavigateCallback | None = navigate_callback
        self._render_cb: RenderCallback | None = render_callback
        # Argument transmis par le bouton cliqué (ex: arg="{task.id}")
        self.arg: str = ""
        # Stockage libre par utilisateur (fusionné avec ui.state lors du rendu)
        self.state: dict[str, Any] = {}
        # Requêtes asynchrones en attente de réponse du client (ex: get_value)
        self._pending: dict[str, asyncio.Future[Any]] = {}

    async def send_json(self, payload: dict[str, Any]) -> None:
        """Envoie un message conforme au protocole JSON Real UI vers cet utilisateur."""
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
            await self.send_json(
                {
                    "type": "patch",
                    "target": target_id,
                    "op": "set_value",
                    "value": str(value),
                }
            )
        if checked is not None:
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

    async def get_value(self, target_id: str, timeout: float = 3.0) -> Any:
        """Lit la valeur d'un champ (bool pour checkbox, str pour input/select/textarea)."""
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
            if isinstance(result, bool):
                return result
            return "" if result is None else str(result)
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
    """Registre central de toutes les sessions WebSocket actives."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    @property
    def count(self) -> int:
        """Retourne le nombre d'utilisateurs actuellement connectés."""
        return len(self._sessions)

    def all_sessions(self) -> list[Session]:
        """Retourne un instantané de toutes les sessions actuellement connectées."""
        return list(self._sessions.values())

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