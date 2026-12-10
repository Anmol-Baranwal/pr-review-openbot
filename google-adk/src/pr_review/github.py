"""Read-only GitHub lookups the Bots use. Public API, no token needed (GITHUB_TOKEN raises the limit)."""

import os
from datetime import datetime, timedelta, timezone

import httpx

DEFAULT_REPO = os.environ.get("PR_REPO", "CopilotKit/CopilotKit")
API = "https://api.github.com"
DEFAULT_LIMIT = int(os.environ.get("PR_LIMIT", "5"))


def _get(path: str, **params) -> httpx.Response:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = httpx.get(f"{API}{path}", params=params, headers=headers, timeout=20)
    r.raise_for_status()
    return r


def list_week_prs(repo: str = DEFAULT_REPO, days: int = 7, limit: int = DEFAULT_LIMIT) -> dict:
    """List open pull requests updated in the last few days, newest first.

    Args:
        repo: "owner/name" of the GitHub repository, for example "CopilotKit/CopilotKit".
        days: How many days back to look. Default 7 (the week).
        limit: Most PRs to return. Default: PR_LIMIT on the server (5).
    """
    since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
    q = f"repo:{repo} is:pr is:open updated:>={since} draft:false"
    items = _get("/search/issues", q=q, sort="updated", order="desc", per_page=min(limit, 50)).json()["items"]
    return {
        "repo": repo,
        "since": since,
        "prs": [
            {"number": i["number"], "title": i["title"], "author": i["user"]["login"],
             "url": i["html_url"], "updated_at": i["updated_at"]}
            for i in items[:limit]
        ],
    }


def get_pr(number: int, repo: str = DEFAULT_REPO) -> dict:
    """Get one pull request: branch, size, changed files, the top-level folders it touches and its CI status.

    Args:
        number: The pull request number.
        repo: "owner/name" of the GitHub repository.
    """
    pr = _get(f"/repos/{repo}/pulls/{number}").json()
    files = _get(f"/repos/{repo}/pulls/{number}/files", per_page=100).json()
    paths = [f["filename"] for f in files]
    areas = sorted({"/".join(p.split("/")[:2]) if p.count("/") >= 2 else p.split("/")[0] for p in paths})
    checks = _get(f"/repos/{repo}/commits/{pr['head']['sha']}/check-runs", per_page=100).json()
    runs = checks.get("check_runs", [])
    failing = [c["name"] for c in runs if c.get("conclusion") in ("failure", "timed_out", "cancelled")]
    pending = [c["name"] for c in runs if c.get("status") != "completed"]
    return {
        "number": number,
        "title": pr["title"],
        "author": pr["user"]["login"],
        "url": pr["html_url"],
        "base": pr["base"]["ref"],
        "head_sha": pr["head"]["sha"],
        "mergeable_state": pr.get("mergeable_state"),
        "additions": pr["additions"],
        "deletions": pr["deletions"],
        "changed_files": pr["changed_files"],
        "files": paths[:60],
        "areas": areas,
        "ci": {"total": len(runs), "failing": failing, "pending": pending},
        "clone": {
            "repo_url": f"https://github.com/{repo}.git",
            "fetch_ref": f"pull/{number}/head",
        },
    }
