"""Where the Tester leaves verdicts and the Chief of Staff waits for the finished review.

OpenBot's handoff (`message_bot`) is one-way: the Tester's answer lands in the conversation later and
nothing wakes the Chief. So the Tester records each verdict here, on this service, and marks the
review done; the Chief's `wait_for_review` returns when it does. The Chief's run stays open the
whole time, so it can show the board while the person is watching.

One Cloud Run instance (--max-instances 1), so module state is shared by every Bot's run.
"""

import asyncio
import os
import time

import httpx

STATE: dict = {"verdicts": {}, "done_at": 0.0}


def record_verdict(pr_number: int, verdict: str, title: str, author: str, url: str,
                   ci: str, checked: str, note: str = "") -> dict:
    """Record your verdict for one pull request.

    Args:
        pr_number: The pull request number.
        verdict: PASS, FAIL or BLOCKED.
        title: The pull request title.
        author: The pull request author's GitHub login.
        url: The pull request URL.
        ci: CI status on GitHub, for example "green".
        checked: What you checked, in a few plain words, for example "installed and app starts".
        note: For FAIL or BLOCKED, one plain sentence on what broke. Empty for PASS.
    """
    STATE["verdicts"][int(pr_number)] = {
        "number": int(pr_number), "verdict": verdict.upper().split()[0], "title": title,
        "author": author, "url": url, "ci": ci, "checked": checked, "note": note, "at": time.time(),
    }
    return {"recorded": True}


def mark_review_done() -> dict:
    """Mark the review finished, after you recorded a verdict for every PR."""
    STATE["done_at"] = time.time()
    return {"done": True}


async def wait_for_review(max_minutes: int = 1) -> dict:
    """Wait until the Tester finishes this review, then return every verdict it recorded.

    Waits at most max_minutes (default 1) so it never holds the harness for long. If the result
    says finished is false, call it again; repeat until finished is true (up to 45 times).

    Args:
        max_minutes: Most minutes to wait. Default 1 (call again until finished).
    """
    start = STATE.setdefault("asked_at", time.time())
    deadline = time.monotonic() + max_minutes * 60
    state = await _review_state()
    while state["done_at"] < start and time.monotonic() < deadline:
        await asyncio.sleep(15)
        state = await _review_state()
    verdicts = [{k: v for k, v in x.items() if k != "at"}
                for x in state["verdicts"].values() if x["at"] >= start]
    finished = state["done_at"] >= start
    if finished:
        STATE.pop("asked_at", None)
    return {"finished": finished, "verdicts": sorted(verdicts, key=lambda x: -x["number"]) if finished else [],
            "recorded_so_far": len(verdicts)}


async def _review_state() -> dict:
    """This process's state, or the Tester's service state when REVIEW_STATE_URL is set.

    On Antigravity the Chief runs in its own Cloud Run service: a long tool call in the same harness
    process stopped the Tester's runs. So the Chief reads the Tester service's /review-state.
    """
    url = os.environ.get("REVIEW_STATE_URL", "").strip()
    if not url:
        return STATE
    key = os.environ.get("OPENBOT_AGENT_KEY", "").strip()
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(url, headers={"Authorization": f"Bearer {key}"})
        r.raise_for_status()
        data = r.json()
    return {"done_at": data["done_at"], "verdicts": {int(k): v for k, v in data["verdicts"].items()}}
