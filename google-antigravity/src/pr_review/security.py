"""The Bot's Key is the only thing that lets OpenBot in.

OpenBot sends `Authorization` with exactly what was typed in the Bot's Key field (type
`Bearer <token>` there). It cannot mint Google ID tokens, so Cloud Run's IAM invoker check is off
and this check is the gate. Not `x-openbot-agent-token`: that header is how OpenBot reaches the
harnesses it starts itself, never a Bot at your own address.
"""

import hmac

from fastapi import Request
from fastapi.responses import JSONResponse


def key_is_valid(header: str | None, key: str) -> bool:
    offered = (header or "").strip().encode("utf-8")
    return bool(key) and hmac.compare_digest(offered, f"Bearer {key}".encode("utf-8"))


def require_key(key: str):
    async def middleware(request: Request, call_next):
        # /health stays open for Cloud Run probes; the run route and /capabilities need the key.
        if request.url.path != "/health" and not key_is_valid(request.headers.get("authorization"), key):
            return JSONResponse({"error": "unauthorised"}, status_code=401)
        return await call_next(request)

    return middleware
