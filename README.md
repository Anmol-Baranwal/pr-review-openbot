# pr-review-openbot

An AI team in [OpenBot](https://open.bot) that reviews a repo's pull requests every week: it finds the
week's PRs, tests each one on OpenBot's computer, saves the results, and shows a review board in chat.

The same three-Bot team is built twice, once per Google agent framework:

| Folder | Framework | Model |
|---|---|---|
| `google-adk/` | Google ADK 2.16 + `ag-ui-adk` 0.15.1 | OpenAI `gpt-5.5` through LiteLLM |
| `google-antigravity/` | Google Antigravity SDK 0.1.24 + `ag-ui-antigravity` 0.2.1 | `gemini-4-hydrogen` on Agent Platform, keyless |

## The three Bots

| Bot | Path | Job |
|---|---|---|
| **Chief of Staff** | `/chief` | Runs the team. Sends **one** message to the Tester ("Review this week's PRs."), waits for it to finish, hands the verdicts to the Reporter, then shows the review board in chat. |
| **Tester** | `/tester` | Does the work. Finds the week's PRs itself, then for each one: clones it on its OpenBot computer, installs and runs the tests / lint / build for what it touches, and records a verdict (PASS, FAIL or BLOCKED) with what it checked. |
| **Reporter** | `/reporter` | Writes it down: a sheet artifact plus a new Notion page. |

Every request needs the Bot's Key (`Authorization: Bearer <key>`); `/health` is open.

## How one review runs

1. Person to Chief: "Run this week's PR review."
2. Chief calls `message_bot` once to the Tester, then calls `wait_for_review`.
3. Tester calls `list_week_prs`, then per PR `get_pr`, tests it on the OpenBot computer, and calls `record_verdict`. When all are done it calls `mark_review_done`.
4. `wait_for_review` returns all verdicts. Chief sends them to the Reporter (`message_bot`).
5. Chief calls `pr_board_ui`, then OpenBot's `generateSandboxedUi` with the four fields it returns (`initialHeight`, `html`, `css`, `jsFunctions`), so the board shows in chat at full height.

Why it is built this way (all learned the hard way, details in the team's bug log):

- **Handoffs are one-way in OpenBot.** The asking Bot is not woken when the answer lands. So the Chief does not wait on the handoff answer; the Tester writes verdicts into shared in-memory state (`verdicts.py`) and the Chief polls it with `wait_for_review`. This needs **one** Cloud Run instance (`--max-instances 1`).
- **A Bot can hand off at most 3 times per run** (`BOT_HANDOFF_MAX_PER_RUN`). That is why the Chief sends one message for the whole review instead of one per PR.
- **Follow-up runs have no browser**, so `generateSandboxedUi` is not offered there. The board is drawn in the same run that started the review.
- **The board uses `generateSandboxedUi`, not A2UI or a Playground component:** A2UI Grid stacks the lanes, and Playground components are clipped at 200px and can't open links.

## The review board

Three lanes side by side, one card per PR: **Ready to merge** (PASS), **Needs a look** (FAIL), **Couldn't test** (BLOCKED). Each card shows the PR number, title, author, what was checked, CI status and a link. Source: `src/pr_review/board/` (html, css, js) built by `board_ui.py`. A standalone copy for OpenBot's component gallery is in `openbot-component/`.

## Which PRs get reviewed

`list_week_prs` (`src/pr_review/github.py`):

- Open, non-draft PRs **updated in the last `PR_DAYS` days** (default 7).
- It fetches up to 50 of those, **sorts them by priority**, then keeps the top `PR_LIMIT`:
  - **high:** title says security, vulnerability, CVE, regression, hotfix or breaking, or the PR has a security / bug / critical / regression / priority label
  - **medium:** other fixes (title starts with `fix` or `bug`, or has `fix(`)
  - **normal:** everything else
- Within a level, newest first. Each PR carries a `priority` field.
- The priority only changes **which PRs are picked and the order they are tested**. The board and the Reporter's sheet look the same (the priority is not shown on cards).

## Settings

| Variable | Where | Default | What |
|---|---|---|---|
| `OPENBOT_AGENT_KEY` | both | required | The Bot Key. OpenBot sends `Bearer <this>`. |
| `PR_REPO` | both | `CopilotKit/CopilotKit` | Repo to review, `owner/name`. |
| `PR_LIMIT` | both | `5` | Most PRs per review. |
| `PR_DAYS` | both | `7` | Look at PRs updated in the last N days. |
| `GITHUB_TOKEN` | both | none | Optional, raises the GitHub API rate limit (all calls are read-only). |
| `OPENAI_API_KEY`, `ADK_MODEL` | ADK | `openai/gpt-5.5` | Model through LiteLLM. |
| `DEBUG_RUNS` | ADK | `false` | Logs what OpenBot sends on each run. |
| `GOOGLE_GENAI_USE_ENTERPRISE`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` | Antigravity | `true`, your project, `global` | Keyless Gemini through Agent Platform. Or set `GEMINI_API_KEY` locally. |
| `ANTIGRAVITY_MODEL` | Antigravity | `gemini-4-hydrogen` | |
| `REVIEW_STATE_URL` | Antigravity Chief service only | none | The Tester service's `/review-state`, so the Chief reads progress from it. |

## Deployed today

Project `gen-lang-client-0728762102`, region `us-central1`, set to review 10 PRs of `awesome-llm-apps`:

| Service | URL | Bots |
|---|---|---|
| `pr-review-adk` | https://pr-review-adk-aeau4bwwbq-uc.a.run.app | `/chief`, `/tester`, `/reporter` |
| `pr-review-antigravity` | https://pr-review-antigravity-aeau4bwwbq-uc.a.run.app | `/tester`, `/reporter` |
| `pr-review-antigravity-chief` | https://pr-review-antigravity-chief-aeau4bwwbq-uc.a.run.app | `/chief` |

The Antigravity Chief runs as its own service because a long-running tool (the Chief's wait) in the same process as the Tester made the Tester stop silently. On Antigravity, `wait_for_review` waits 1 minute per call and the Chief calls it again until the review is done; the Chief service reads the Tester's state over `REVIEW_STATE_URL`.

The `PR_DAYS` + priority change is **not deployed yet**: the running services still pick the newest PRs. Redeploy (below) to pick it up.

## Results so far

- **Google ADK:** 10 PRs in about 10 minutes, 9 ready to merge, 1 fail (packaging). Board, sheet and Notion page all worked.
- **Google Antigravity:** much slower, about 40 minutes for 4 PRs, and it hit its tool-call cap on one PR (marked BLOCKED). We cut that run at 4 PRs.

## Run locally

```bash
cd google-adk            # or google-antigravity
cp .env.example .env     # fill in the values
uv sync
set -a; . ./.env; set +a
uv run uvicorn pr_review.server:app --port 8000
```

OpenBot Cloud can't reach your laptop; use OpenBot Desktop for a local run, or deploy.

## Deploy

```bash
# ADK (one service with all three Bots)
PR_REPO=owner/name PR_LIMIT=10 PR_DAYS=7 ./google-adk/deploy.sh

# Antigravity: Tester + Reporter service, then the Chief service pointed at it
PR_REPO=owner/name PR_LIMIT=10 ./google-antigravity/deploy.sh
SERVICE=pr-review-antigravity-chief REVIEW_STATE_URL=https://pr-review-antigravity-aeau4bwwbq-uc.a.run.app/review-state \
  PR_REPO=owner/name PR_LIMIT=10 ./google-antigravity/deploy.sh
```

Both scripts run `gcloud run deploy --source .` with one instance (min and max 1, no CPU throttling), the keys in Secret Manager and the Cloud Run invoker check off (OpenBot sends the Bot Key, not a Google token).

## Set up in OpenBot (about 5 minutes)

1. **New Bot > Bring your own agent > Google ADK** (or Google Antigravity), three times: Chief of Staff, Tester, Reporter, each with the service URL plus `/chief`, `/tester` or `/reporter`, and `Bearer <key>` in the Key field. (Antigravity Chief: use the `-chief` service URL.)
2. On the Chief's **Setup** page, under **Bots it can ask**, add its Tester and Reporter.
3. Under **Apps**, connect Notion so the Reporter can save its page.
4. **Settings > Approvals > Ask before:** set to **Risky changes**, or every handoff waits for a click.
5. Open a chat with the Chief and send: "Run this week's PR review."

## Things to know

- The shared OpenBot computer has 5 GiB and no pnpm (global installs are denied): the Tester uses `npx --yes pnpm@10`, checks `df -h` and deletes old clones first.
- The Tester marks FAIL only when the error is in the PR's changed files; it builds workspace dependencies first to avoid false failures.
- ADK + LiteLLM can send tool calls with empty arguments; `agents.py` wraps the model (`CompleteToolCallsLiteLlm`) to fix that, and `openbot.py` drops repeated text and folds handoff answers into the newest user message.
