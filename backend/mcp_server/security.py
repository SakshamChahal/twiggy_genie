"""Bearer-token authentication context and ASGI middleware for Twiggy MCP Server."""

from __future__ import annotations

import contextvars
import os
from typing import Any, Optional

import httpx
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

current_bearer_token: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar(
    "current_bearer_token", default=None
)
current_user_profile: contextvars.ContextVar[Optional[dict[str, Any]]] = contextvars.ContextVar(
    "current_user_profile", default=None
)


def get_commerce_api_url() -> str:
    return os.getenv("COMMERCE_API_URL", "http://127.0.0.1:8000").rstrip("/")


def get_active_token() -> str:
    token = current_bearer_token.get()
    if not token:
        raise PermissionError("Missing authenticated bearer token in MCP request context.")
    return token


async def verify_bearer_token(token: str) -> Optional[dict[str, Any]]:
    """Verify bearer token directly against Twiggy Commerce API /api/profile."""
    url = f"{get_commerce_api_url()}/api/profile"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers={"Authorization": f"Bearer {token}"})
        if resp.status_code == 200:
            return resp.json()
        return None


class BearerAuthMiddleware(BaseHTTPMiddleware):
    """Enforce per-user bearer-token authentication on all /mcp requests."""

    def __init__(self, app, custom_verifier=None):
        super().__init__(app)
        self._custom_verifier = custom_verifier

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path
        # Allow health probe and CORS preflight without auth
        if path in ("/health", "/healthz") or request.method == "OPTIONS":
            return await call_next(request)

        auth_header = request.headers.get("authorization", "")
        parts = auth_header.strip().split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
            return JSONResponse(
                status_code=401,
                content={
                    "error": "unauthorized",
                    "message": "Missing or malformed Authorization header. Expected 'Bearer <token>'.",
                },
                headers={"WWW-Authenticate": "Bearer"},
            )

        token = parts[1].strip()
        try:
            verifier = self._custom_verifier or verify_bearer_token
            profile = await verifier(token)
        except Exception as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "error": "auth_service_unavailable",
                    "message": f"Failed to verify bearer token with Commerce API: {exc}",
                },
            )

        if not profile:
            return JSONResponse(
                status_code=401,
                content={
                    "error": "invalid_token",
                    "message": "Bearer token is invalid or expired.",
                },
                headers={"WWW-Authenticate": "Bearer"},
            )

        tok_reset = current_bearer_token.set(token)
        usr_reset = current_user_profile.set(profile)
        try:
            return await call_next(request)
        finally:
            current_bearer_token.reset(tok_reset)
            current_user_profile.reset(usr_reset)
