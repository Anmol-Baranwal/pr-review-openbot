# pr-review-openbot

An AI team in [OpenBot](https://open.bot) that reviews a repo's pull requests every week: it finds the
week's PRs, tests each one on OpenBot's computer, saves the results, and shows a review board in chat.

Built with Google ADK 2.16 and `ag-ui-adk` 0.15.1, running on **Gemini 4 Neon** (`gemini-4-neon`)
with a Gemini API key from Google AI Studio (https://aistudio.google.com/apikey). The code is in `google-adk/`.

Deploy your own copy to Cloud Run with `google-adk/deploy.sh`, or run it locally. For the full
picture (setup, limits, next steps) read [HANDOFF.md](HANDOFF.md).

## The three Bots

| Bot | Path | Job |
|---|---|---|
| **Product Manager** | `/product-manager` | Runs the team. Sends **one** message to the Engineer ("Review this week's PRs."), waits for it to finish, hands the verdicts to the Tester, then shows the review board in chat. |
| **Engineer** | `/engineer` | Does the work. Finds the week's PRs, then for each one: clones it on its OpenBot computer, runs the tests, lint or build for what it touches, and records a verdict (PASS, FAIL or BLOCKED) with what it checked. |
| **Tester** | `/tester` | Writes it down: a sheet artifact plus a new Notion page. |

Old paths, still work: `/chief` serves the Product Manager and `/reporter` serves the Tester.

Every request needs the Bot's Key (`Authorization: Bearer <key>`); `/health` is open.

## How one review runs

1. Person to the Product Manager: "Run this week's PR review."
2. The Product Manager calls `message_bot` once to the Engineer, then calls `wait_for_review`.
3. The Engineer calls `list_week_prs`, then for each PR `get_pr`, tests it on the OpenBot computer, and calls `record_verdict`. At the end it calls `mark_review_done`.
4. `wait_for_review` returns all verdicts. The Product Manager sends them to the Tester (`message_bot`).
5. The Product Manager calls `pr_board_ui`, then OpenBot's `generateSandboxedUi` with the four fields it returns, so the board shows in chat.

Why it is built this way:

- **Handoffs are one-way in OpenBot.** The asking Bot is not woken when the answer arrives. So the Engineer writes verdicts into shared in-memory state (`verdicts.py`) and the Product Manager polls it with `wait_for_review`. This needs **one** Cloud Run instance.
- **A Bot can hand off at most 3 times per run.** So the Product Manager sends one message for the whole review, not one per PR.
- **The board uses `generateSandboxedUi`**, because A2UI stacks the lanes and Playground components are cut at 200px and cannot open links. A standalone copy of the board is in `openbot-component/`.

## Which PRs get reviewed

`list_week_prs` (`google-adk/src/pr_review/github.py`) takes open, non-draft PRs updated in the last `PR_DAYS` days, sorts them by priority (security, regression and bug fixes first, then other fixes, then the rest; newest first within a level) and keeps the top `PR_LIMIT`.

## Settings

| Variable | Default | What |
|---|---|---|
| `OPENBOT_AGENT_KEY` | required | The Bot Key. OpenBot sends `Bearer <this>`. |
| `GEMINI_API_KEY` | required | A Gemini API key from Google AI Studio (https://aistudio.google.com/apikey). |
| `ADK_MODEL` | `gemini-4-neon` | The Gemini model id. |
| `PR_REPO` | `CopilotKit/CopilotKit` | Repo to review, `owner/name`. |
| `PR_LIMIT` | `5` | Most PRs per review. |
| `PR_DAYS` | `7` | Look at PRs updated in the last N days. |
| `GITHUB_TOKEN` | none | Optional, raises the GitHub API rate limit (all calls are read-only). |
| `DEBUG_RUNS` | `false` | Logs what OpenBot sends on each run. |

## Run locally

```bash
cd google-adk
cp .env.example .env     # set OPENBOT_AGENT_KEY and GEMINI_API_KEY
uv sync
set -a; . ./.env; set +a
uv run uvicorn pr_review.server:app --port 8000
```

OpenBot Cloud cannot reach your laptop; use OpenBot Desktop for a local run, or deploy.

## Deploy

```bash
PROJECT=your-project PR_REPO=owner/name PR_LIMIT=10 PR_DAYS=7 ./google-adk/deploy.sh
```

It runs `gcloud run deploy --source .` with one instance, the Bot Key and the Gemini API key in
Secret Manager (both read from `google-adk/.env`), and the Cloud Run invoker check off (OpenBot sends
the Bot Key, not a Google token). If `.env` has no `GEMINI_API_KEY`, it uses the key already stored
in the secret `gemini-api-key` (change the name with `GEMINI_SECRET`).

## Set up in OpenBot

1. **New Bot > Bring your own agent > Google ADK**, three times: Product Manager, Engineer, Tester. URL: the service URL plus `/product-manager`, `/engineer` or `/tester`. Key: `Bearer <key>`.
2. On the Product Manager's **Setup** page, under **Bots it can ask**, add the Engineer and the Tester.
3. Under **Apps**, connect Notion so the Tester can save its page.
4. **Settings > Approvals > Ask before:** set to **Risky changes**, or every handoff waits for a click.
5. Message the Product Manager: "Run this week's PR review."
