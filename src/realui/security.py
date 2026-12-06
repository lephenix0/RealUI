from __future__ import annotations

import inspect
import re
import secrets
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


@dataclass
class SecurityConfig:
    """Configuration centralisée du socle de sécurité Real UI."""

    allowed_origins: set[str] | None = None
    max_ws_message_bytes: int = 65_536
    max_field_bytes: int = 16_384
    rate_limit_max_events: int = 120
    rate_limit_window_seconds: float = 5.0
    max_active_sessions: int = 1000
    session_resume_ttl_seconds: float = 300.0
    enable_csp: bool = True
    frame_options: str = "DENY"

    def __post_init__(self) -> None:
        if self.allowed_origins is not None:
            self.allowed_origins = {
                origin.strip().rstrip("/").lower()
                for origin in self.allowed_origins
                if isinstance(origin, str) and origin.strip()
            }


def is_origin_allowed(
    origin: str | None,
    host: str | None,
    config: SecurityConfig,
    *,
    dev_mode: bool = False,
    allow_missing_origin: bool | None = None,
) -> bool:
    """
    Valide l'en-tête `Origin` contre l'en-tête `Host` et `SecurityConfig.allowed_origins`
    afin de bloquer les attaques CSWSH (Cross-Site WebSocket Hijacking).
    """
    if origin is None or not origin.strip():
        if allow_missing_origin is not None:
            return bool(allow_missing_origin)
        if dev_mode:
            return True
        if config.allowed_origins is not None:
            return False
        return True

    parsed = urlparse(origin.strip())
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return False
    if not parsed.netloc or parsed.username or parsed.password:
        return False
    if parsed.params or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
        return False

    try:
        parsed_port = parsed.port
    except ValueError:
        return False

    if config.allowed_origins is not None:
        normalized_origin = f"{scheme}://{parsed.netloc.lower()}"
        return normalized_origin in config.allowed_origins

    if not host or not host.strip():
        return False

    try:
        host_parsed = urlparse(f"{scheme}://{host.strip().lower()}")
        host_port = host_parsed.port
    except ValueError:
        return False

    if not parsed.hostname or not host_parsed.hostname:
        return False

    default_port = 443 if scheme == "https" else 80
    effective_origin_port = parsed_port if parsed_port is not None else default_port
    effective_host_port = host_port if host_port is not None else default_port

    origin_host = parsed.hostname.lower()
    target_host = host_parsed.hostname.lower()

    if origin_host == target_host and effective_origin_port == effective_host_port:
        return True

    if (
        dev_mode
        and origin_host in {"localhost", "127.0.0.1"}
        and target_host in {"localhost", "127.0.0.1"}
        and effective_origin_port == effective_host_port
    ):
        return True

    return False


def resolve_safe_path(base_dir: Path, relative_path: str) -> Path | None:
    """
    Résout un chemin relatif à l'intérieur de `base_dir` en bloquant
    les octets nuls, chemins absolus et tentatives de Path Traversal (`..`).
    """
    if not relative_path or "\x00" in relative_path:
        return None
    if relative_path.startswith(("/", "\\")):
        return None

    rel_obj = Path(relative_path)
    if rel_obj.is_absolute() or rel_obj.drive:
        return None

    segments = re.split(r"[/\\]", relative_path)
    if ".." in segments:
        return None

    try:
        resolved_base = base_dir.resolve()
        candidate = (resolved_base / relative_path).resolve()
        if not candidate.is_relative_to(resolved_base):
            return None
        if not candidate.is_file():
            return None
        return candidate
    except (OSError, ValueError):
        return None


class SlidingWindowRateLimiter:
    """Limiteur de débit par fenêtre glissante pour les événements WebSocket d'une session."""

    def __init__(
        self,
        max_events: int = 30,
        window_seconds: float = 5.0,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._clock = clock
        self._buckets: dict[str, deque[float]] = {}

    def allow(self, session_id: str) -> bool:
        """Autorise ou refuse un événement pour `session_id` selon le quota de la fenêtre."""
        if self.max_events <= 0:
            return False

        now = self._clock()
        cutoff = now - self.window_seconds
        bucket = self._buckets.get(session_id)
        if bucket is None:
            bucket = deque()
            self._buckets[session_id] = bucket

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_events:
            return False

        bucket.append(now)
        return True

    def clear(self, session_id: str) -> None:
        """Purge l'historique d'horodatages d'une session détruite."""
        self._buckets.pop(session_id, None)


def is_value_oversized(value: Any, max_bytes: int) -> bool:
    """Retourne True si `value` est une chaîne dépassant `max_bytes` en UTF-8."""
    if max_bytes <= 0 or not isinstance(value, str):
        return False
    return len(value.encode("utf-8")) > max_bytes


def find_oversized_field(values: dict[str, Any], max_bytes: int) -> str | None:
    """Retourne le nom du premier champ de formulaire dépassant `max_bytes`, sinon None."""
    if max_bytes <= 0:
        return None
    for field_name, field_value in values.items():
        if is_value_oversized(field_value, max_bytes):
            return str(field_name)
    return None


def generate_csp_nonce() -> str:
    """Génère un nonce cryptographique aléatoire pour la directive `script-src` de la CSP."""
    return secrets.token_urlsafe(16)


def build_security_headers(
    config: SecurityConfig, *, nonce: str | None = None
) -> dict[str, str]:
    """Construit le dictionnaire des en-têtes HTTP de sécurité (dont la CSP à nonce)."""
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": config.frame_options,
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    }
    if config.enable_csp and nonce:
        headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self' ws: wss:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "frame-ancestors 'none'"
        )
    return headers


def normalize_guards(
    guard: Callable[..., Any] | Iterable[Callable[..., Any]] | None,
) -> list[Callable[..., Any]]:
    """Normalise un garde unique ou une collection de gardes en liste de callables."""
    if guard is None:
        return []
    if callable(guard):
        return [guard]
    guards = list(guard)
    for fn in guards:
        if not callable(fn):
            raise TypeError(f"Un garde doit être callable, reçu : {type(fn).__name__}")
    return guards


async def check_action_guards(
    guards: Iterable[Callable[..., Any]], session: Any, action_name: str
) -> bool:
    """
    Exécute séquentiellement une liste de gardes synchrones ou asynchrones.
    Retourne `False` dès qu'un garde renvoie une valeur fausse ou lève `PermissionError`.
    """
    for guard_fn in guards:
        try:
            sig = inspect.signature(guard_fn)
            params = list(sig.parameters.values())
            if "action_name" in sig.parameters:
                result = guard_fn(session, action_name=action_name)
            elif len(params) >= 2 or any(
                p.kind == inspect.Parameter.VAR_POSITIONAL for p in params
            ):
                result = guard_fn(session, action_name)
            else:
                result = guard_fn(session)

            if inspect.isawaitable(result):
                result = await result
        except PermissionError:
            return False

        if not bool(result):
            return False
    return True
