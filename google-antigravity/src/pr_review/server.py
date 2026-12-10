"""ASGI app: POST /chief, /tester, /reporter (AG-UI), GET <path>/capabilities, GET /health (open)."""

import os

from ag_ui_antigravity import create_antigravity_app

from .agents import build
from .security import require_key

ROLES = ("chief", "tester", "reporter")


def create_app():
    key = (os.environ.get("OPENBOT_AGENT_KEY") or "").strip()
    if not key:
        raise RuntimeError("OPENBOT_AGENT_KEY is not set: refusing to start an open endpoint.")
    app = create_antigravity_app({role: build(role) for role in ROLES}, path="/")
    app.middleware("http")(require_key(key))

    @app.get("/review-state")
    async def review_state():
        # Behind the key middleware. Read by the Chief's separate service (REVIEW_STATE_URL).
        from .verdicts import STATE
        return {"done_at": STATE["done_at"], "verdicts": {str(k): v for k, v in STATE["verdicts"].items()}}

    @app.get("/health")
    async def health():
        return {"ok": True, "bots": [f"/{r}" for r in ROLES]}

    return app


app = create_app()
