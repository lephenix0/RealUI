from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from realui.security import normalize_guards


class Router:
    """
    Regroupe des actions Real UI dans un module Python séparé,
    puis les enregistre dans l'application principale via `ui.include(router)`.
    """

    def __init__(self, prefix: str = "") -> None:
        # Préfixe optionnel appliqué devant chaque nom d'action (ex: "tasks" -> "tasks.create")
        self.prefix = prefix.strip()
        # Registre local des actions collectées par ce routeur
        self.actions: dict[str, Callable[..., Any]] = {}
        # Gardes spécifiques par nom complet d'action et gardes globaux du routeur
        self.guards: dict[str, list[Callable[..., Any]]] = {}
        self.router_guards: list[Callable[..., Any]] = []

    def guard(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Décorateur enregistrant un garde global appliqué à toutes les actions de ce routeur."""
        self.router_guards.append(fn)
        return fn

    def action(
        self,
        fn: Callable[..., Any] | None = None,
        *,
        name: str | None = None,
        guard: Callable[..., Any] | Iterable[Callable[..., Any]] | None = None,
    ) -> Callable[..., Any]:
        """
        Décorateur d'enregistrement d'action : `@router.action` ou `@router.action(name="...", guard=...)`.
        Construit automatiquement le nom complet préfixé si `self.prefix` est défini.
        """
        action_guards = normalize_guards(guard)

        def _register(func: Callable[..., Any]) -> Callable[..., Any]:
            base_name = name or func.__name__
            full_name = f"{self.prefix}.{base_name}" if self.prefix else base_name
            self.actions[full_name] = func
            if action_guards:
                self.guards.setdefault(full_name, []).extend(action_guards)
            return func

        # Prend en charge l'usage direct `@router.action` et paramétré `@router.action(name=...)`
        if fn is not None:
            return _register(fn)
        return _register
