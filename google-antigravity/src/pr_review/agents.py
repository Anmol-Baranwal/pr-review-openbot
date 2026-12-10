"""The three Bots on Google's Antigravity harness, with only the tools OpenBot governs.

Built on `ag_ui_antigravity` plus OpenBot's `whole_thread.py` (vendored, MIT): every new harness
session starts from the whole thread OpenBot sends, with the Bot's role as instructions. The
harness's own shell, file, subagent and web tools are off, so cloning and testing happen on the
Bot's OpenBot computer, under OpenBot's approvals and audit trail. The two GitHub lookups are
custom Python tools; read_url_content stays on for reading a page.
"""

import os

from google.antigravity import CapabilitiesConfig
from google.antigravity.types import BuiltinTools, GeminiAPIEndpoint, VertexEndpoint

from . import roles
from .board_ui import pr_board_ui
from .github import get_pr, list_week_prs
from .verdicts import mark_review_done, record_verdict, wait_for_review
from .whole_thread import OpenBotAntigravityAgent

DEFAULT_MODEL = "gemini-4-hydrogen"


def model_endpoint():
    """Agent Platform with the service account (GOOGLE_GENAI_USE_ENTERPRISE=true), else GEMINI_API_KEY."""
    if os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE", "").lower() in ("1", "true"):
        return VertexEndpoint(project=os.environ["GOOGLE_CLOUD_PROJECT"],
                              location=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("Set GEMINI_API_KEY, or GOOGLE_GENAI_USE_ENTERPRISE=true for Agent Platform.")
    base = (os.environ.get("GEMINI_BASE_URL") or "").strip()
    return GeminiAPIEndpoint(base_url=base, api_key=key) if base else GeminiAPIEndpoint(api_key=key)


class PRReviewAgent(OpenBotAntigravityAgent):
    async def run(self, input_data):
        # Forwarded props are for OpenBot's bundled harnesses; OpenBot sends no `resume`.
        input_data = input_data.model_copy(update={"forwarded_props": {}, "resume": None})
        async for event in super().run(input_data):
            yield event


SPECS = {
    "chief": (roles.CHIEF, [wait_for_review, pr_board_ui]),
    "tester": (roles.TESTER, [list_week_prs, get_pr, record_verdict, mark_review_done]),
    "reporter": (roles.REPORTER, []),
}


def build(role: str) -> PRReviewAgent:
    text, tools = SPECS[role]
    workspace = os.path.join(os.environ.get("ANTIGRAVITY_WORKSPACE", "/srv/w"), role)
    os.makedirs(workspace, exist_ok=True)
    return PRReviewAgent(
        model=os.environ.get("ANTIGRAVITY_MODEL", DEFAULT_MODEL),
        endpoint=model_endpoint(),
        system_instructions=text,
        tools=tools,
        capabilities=CapabilitiesConfig(enable_subagents=False, enabled_tools=[BuiltinTools.READ_URL_CONTENT]),
        experimental_app_context=True,
        workspaces=[workspace],
        save_dir=os.environ.get("ANTIGRAVITY_SAVE_DIR") or None,
        max_tool_calls_per_turn=int(os.environ.get("ANTIGRAVITY_MAX_TOOL_CALLS", "60")),
    )
