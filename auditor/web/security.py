"""Security layer of the web interface, as one pure ASGI middleware.

Checks, in this order, for every HTTP request:

1. ``Host`` must be a loopback name (anti DNS-rebinding): a hostile page that rebinds its domain to
   127.0.0.1 still sends its own domain in ``Host``.
2. State-changing requests carrying an ``Origin`` must come from a loopback origin (anti CSRF).
3. ``/api/*`` requires ``Authorization: Bearer <session token>`` (random at each start, compared in
   constant time). The token travels in a header, never in a cookie, so the browser never sends it on
   its own.
4. The request body is capped (uploads: configured size; other requests: 1 MB), on the real bytes
   received and not only on ``Content-Length``.

Every response gets strict security headers (CSP without inline script, no framing, no sniffing, no
referrer; ``no-store`` on the API).
"""

from __future__ import annotations

import hmac
import json
import logging
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from typing import Any

logger = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
DEFAULT_BODY_LIMIT = 1024 * 1024

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; "
    "base-uri 'none'; form-action 'self'"
)
SECURITY_HEADERS = [
    (b"content-security-policy", CONTENT_SECURITY_POLICY.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
]


class BodyTooLargeError(Exception):
    """The request body exceeds its cap."""


def host_name(value: str) -> str:
    """Return the host name of a ``Host`` header or of an origin, without port nor brackets."""
    value = value.strip().lower()
    if "://" in value:
        value = value.split("://", 1)[1]
    value = value.split("/", 1)[0]
    if value.startswith("["):  # [::1]:8765
        return value[1:].split("]", 1)[0]
    if value.count(":") == 1:
        return value.split(":", 1)[0]
    return value


class SecurityMiddleware:
    """Apply the checks described in the module docstring.

    Args:
        app: Wrapped ASGI application.
        token: Session token required on ``/api``.
        upload_limit: Body cap of ``/api/uploads``, in bytes.
        extra_hosts: Additional accepted host names (when serving on a non-loopback address).
    """

    def __init__(self, app: ASGIApp, *, token: str, upload_limit: int,
                 extra_hosts: Iterable[str] = ()) -> None:
        """Store the settings."""
        self.app = app
        self.token = token.encode()
        self.upload_limit = upload_limit
        self.allowed_hosts = LOOPBACK_HOSTS | {h.lower() for h in extra_hosts}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check the request, then run the application with a capped body and secured headers."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope["headers"]}
        path: str = scope["path"]
        method: str = scope["method"]
        is_api = path == "/api" or path.startswith("/api/")

        refusal = self._refusal(headers, method, is_api)
        if refusal is not None:
            status, message = refusal
            logger.warning("requête refusée (%d) : %s %s — %s", status, method, path, message)
            await _send_json(send, status, {"detail": message}, is_api)
            return

        limit = self.upload_limit if path == "/api/uploads" else DEFAULT_BODY_LIMIT
        too_large = {"detail": f"envoi trop volumineux (max {max(limit // 1048576, 1)} Mo)"}
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            await _send_json(send, 413, too_large, is_api)
            return

        received = 0
        started = False

        async def capped_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLargeError
            return message

        async def secured_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                extra = list(SECURITY_HEADERS)
                if is_api:
                    extra.append((b"cache-control", b"no-store"))
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        try:
            await self.app(scope, capped_receive, secured_send)
        except BodyTooLargeError:
            if not started:
                await _send_json(send, 413, too_large, is_api)

    def _refusal(self, headers: dict[str, str], method: str, is_api: bool) -> tuple[int, str] | None:
        """Return ``(status, reason)`` when the request must be refused."""
        if host_name(headers.get("host", "")) not in self.allowed_hosts:
            return 400, "hôte non autorisé"
        origin = headers.get("origin")
        if method in UNSAFE_METHODS and origin is not None and host_name(origin) not in self.allowed_hosts:
            return 403, "origine non autorisée"
        if is_api:
            scheme, _, supplied = headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not hmac.compare_digest(supplied.strip().encode(), self.token):
                return 401, "jeton de session manquant ou invalide"
        return None


async def _send_json(send: Send, status: int, payload: dict[str, Any], is_api: bool) -> None:
    """Send a small JSON error response with the security headers."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = [(b"content-type", b"application/json; charset=utf-8"),
               (b"content-length", str(len(body)).encode()), *SECURITY_HEADERS]
    if is_api:
        headers.append((b"cache-control", b"no-store"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
