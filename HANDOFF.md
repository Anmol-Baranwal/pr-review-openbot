# Handoff: PR review team for OpenBot

For Jerel. This file explains what the project is, what is running right now, how to run and deploy
it, how to set it up in OpenBot, what its limits are, and what to do next.

## What this is

This is a team of three AI agents (OpenBot calls them Bots) that reviews the open pull requests of
one GitHub repo once a week. You send one message to the Product Manager Bot. The Engineer Bot then
finds the week's most important PRs, clones each one on OpenBot's computer, runs its tests, lint or
build, and gives each PR a verdict. The Reporter Bot saves the results as a sheet and a Notion page,
and the Product Manager shows a review board in the chat. The agents are written in Python with
Google ADK, speak the AG-UI protocol, run on Gemini 4 Neon through Google Cloud, and are deployed as
one Cloud Run service. OpenBot (https://open.bot) connects to them as "Bring your own agent > Google
ADK" Bots.

## The three Bots

All three Bots live in one service. Each one has its own URL path.

| Bot | Path | What it does |
|---|---|---|
| Product Manager | `/product-manager` | Runs the team. It sends one message to the Engineer, waits until the Engineer is finished, sends the verdicts to the Reporter, and shows the review board in the chat. It never tests anything itself. |
| Engineer | `/engineer` | Does the testing. It lists the week's PRs, and for each PR it clones the code on its OpenBot computer, runs the checks that fit the files the PR changed, and records a verdict: PASS, FAIL or BLOCKED. It never comments on, approves or changes anything on GitHub. |
| Reporter | `/reporter` | Writes the results down. It creates a sheet artifact in OpenBot and a new Notion page with the same results. It never changes a verdict. |

Old paths, still work: `/chief` serves the Product Manager and `/tester` serves the Engineer. These
were the names before the rename (Chief of Staff and Tester), so Bots that were set up with the old
paths keep working.

The instructions for each Bot are in `google-adk/src/pr_review/roles.py`. The tools each Bot gets
are listed in `google-adk/src/pr_review/agents.py`.

## How one review runs, step by step

1. A person sends the Product Manager: "Run this week's PR review."
2. The Product Manager calls OpenBot's `message_bot` tool once, to the Engineer Bot, with the text
   "Review this week's PRs."
3. The Product Manager writes one short line ("The Engineer is reviewing this week's PRs.") and calls
   its own tool `wait_for_review`. This tool checks every 15 seconds whether the Engineer is done.
   It waits up to 45 minutes.
4. The Engineer calls `list_week_prs`. This returns open, non-draft PRs updated in the last
   `PR_DAYS` days, with the most important first (security, regression and bug fixes, then other
   fixes, then the rest, newest first within each level), cut to `PR_LIMIT` PRs.
5. For each PR, the Engineer:
   1. calls `get_pr` to get the changed files, the folders they touch, the CI status and how to
      clone it;
   2. on its OpenBot computer, checks free disk space, deletes old clones if needed, then clones the
      repo and checks out the PR;
   3. runs the checks that fit what the PR touches (for a Python app: install, compile, tests, and
      a 40 second start for a Streamlit app; for a pnpm monorepo: install, build dependencies, type
      check, test, build; for docs only: check that changed links work);
   4. deletes the clone and calls `record_verdict` with the verdict, what it checked and a one line
      note.
6. After the last PR, the Engineer calls `mark_review_done`.
7. `wait_for_review` sees that the review is done and returns every verdict to the Product Manager.
8. The Product Manager calls `message_bot` to the Reporter Bot with one line per PR. The Reporter
   creates the sheet artifact and the Notion page.
9. The Product Manager calls `pr_board_ui` with the verdicts, then calls OpenBot's
   `generateSandboxedUi` with the four fields that `pr_board_ui` returned. The board appears in the
   chat with three lanes: Ready to merge (PASS), Needs a look (FAIL) and Couldn't test (BLOCKED).
10. The Product Manager ends with the PR links and a one line summary.

## What is deployed right now

| Item | Value |
|---|---|
| Cloud Run service | `pr-review-adk` |
| Service URL | https://pr-review-adk-aeau4bwwbq-uc.a.run.app |
| Bot paths | `/product-manager`, `/engineer`, `/reporter` (old paths `/chief` and `/tester` still work) |
| Health check | https://pr-review-adk-aeau4bwwbq-uc.a.run.app/health (no key needed) |
| Google Cloud project | `gen-lang-client-0728762102` |
| Region | `us-central1` |
| Revision | `pr-review-adk-00015-d9l` (deployed 2026-12-16) |
| Model | `gemini-4-neon` on Agent Platform (Vertex AI), location `global`, no model key |
| Service account | `pr-review-adk@gen-lang-client-0728762102.iam.gserviceaccount.com`, with the role `roles/aiplatform.user` |
| Bot Key | in Secret Manager as `pr-review-adk-agent-key` |
| Repo it reviews | `Shubhamsaboo/awesome-llm-apps` |
| PRs per review | `PR_LIMIT=10` |
| Days to look back | `PR_DAYS=7` |
| Debug logs | `DEBUG_RUNS=false` |
| Instances | exactly one (min 1, max 1), CPU always on, request timeout 60 minutes, 1 GiB memory |

To read the Bot Key without printing it to your screen history, put it in a shell variable:

```bash
KEY=$(gcloud secrets versions access latest --secret=pr-review-adk-agent-key --project=gen-lang-client-0728762102)
```

## How to run it locally

OpenBot Desktop can reach `localhost`, so you can test a local server with it. OpenBot Cloud cannot
reach your laptop. For OpenBot Cloud, deploy to Cloud Run (next section).

```bash
cd google-adk
cp .env.example .env
# In .env: set OPENBOT_AGENT_KEY (for example the output of `openssl rand -hex 32`)
# and GOOGLE_CLOUD_PROJECT (your project id). Keep ADK_MODEL=gemini-4-neon.
gcloud auth application-default login   # Gemini uses these credentials, no model key
uv sync
set -a; . ./.env; set +a
uv run uvicorn pr_review.server:app --port 8000
```

Then check it: `curl localhost:8000/health`.

If you prefer a Gemini API key, remove the three `GOOGLE_` lines from `.env` and set
`GEMINI_API_KEY` instead. If you want OpenAI, set `ADK_MODEL=openai/gpt-5.5` and `OPENAI_API_KEY`.

Your Google account needs the role `roles/aiplatform.user` (or owner) on the project for the local
Gemini calls to work.

## How to deploy your own copy to Cloud Run

You need the `gcloud` CLI, a Google Cloud project with billing on, and a `.env` file in
`google-adk/` with `OPENBOT_AGENT_KEY` set.

```bash
gcloud auth login
cd google-adk
PROJECT=your-project-id SERVICE=pr-review-adk \
  PR_REPO=Shubhamsaboo/awesome-llm-apps PR_LIMIT=10 PR_DAYS=7 ./deploy.sh
```

The script:

1. turns on the Cloud Run, Cloud Build, Artifact Registry, Secret Manager and Agent Platform APIs;
2. creates a service account named after the service and gives it `roles/aiplatform.user`;
3. stores `OPENBOT_AGENT_KEY` from `.env` in Secret Manager (it never prints it);
4. builds and deploys the service with one instance and the Cloud Run invoker check turned off
   (OpenBot sends the Bot Key, not a Google token, and every Bot path checks that key);
5. prints the service URL and the result of `/health`.

The first deploy takes about 5 minutes. Run it again after every code change.

## How to set it up in OpenBot

1. Create three Bots. For each one: **New Bot > Bring your own agent > Google ADK**.
   - Name: Product Manager. URL: `<service URL>/product-manager`.
   - Name: Engineer. URL: `<service URL>/engineer`.
   - Name: Reporter. URL: `<service URL>/reporter`.
   - In the **Key** field of each Bot, enter `Bearer <key>`, where `<key>` is the value of
     `OPENBOT_AGENT_KEY`.
2. Open the Product Manager's **Setup** page. Under **Bots it can ask**, add the Engineer and the
   Reporter. Without this, the Product Manager cannot send them messages and will say so.
3. Open the Reporter's **Apps** and connect Notion, so the Reporter can create its page.
4. Go to **Settings > Approvals > Ask before** and choose **Risky changes**. With a stricter setting,
   every handoff between Bots waits for you to click approve.
5. Open a chat with the Product Manager and send: "Run this week's PR review."

The Product Manager finds the other Bots by their names in OpenBot. Keep the names Engineer and
Reporter. (A Bot still named Tester also works, because the instructions mention the old name.)

To run the review every week, ask the Product Manager to run it weekly. It creates an OpenBot
routine for Sunday 22:00 in your time zone.

## Settings

All settings are environment variables. `deploy.sh` sets them on Cloud Run. For local runs they come
from `.env`.

| Variable | Default | What it does |
|---|---|---|
| `OPENBOT_AGENT_KEY` | none, required | The Bot Key. OpenBot sends `Bearer <this>`. The server refuses to start without it. |
| `ADK_MODEL` | `gemini-4-neon` | The model. A Gemini model id uses ADK's own Gemini support. A value like `openai/gpt-5.5` goes through LiteLLM and needs `OPENAI_API_KEY`. |
| `GOOGLE_GENAI_USE_ENTERPRISE` | `true` on Cloud Run | Sends Gemini calls to Agent Platform (Vertex AI) with Google credentials, no key. The older name `GOOGLE_GENAI_USE_VERTEXAI` also works. |
| `GOOGLE_CLOUD_PROJECT` | the deploy project | The project that pays for the Gemini calls. |
| `GOOGLE_CLOUD_LOCATION` | `global` | Where Gemini runs. Keep `global`. |
| `GEMINI_API_KEY` | none | Use a Gemini API key instead of Agent Platform (for local runs). |
| `PR_REPO` | `CopilotKit/CopilotKit` | The repo to review, as `owner/name`. The deployed service uses `Shubhamsaboo/awesome-llm-apps`. |
| `PR_LIMIT` | `5` | The most PRs in one review. The deployed service uses 10. |
| `PR_DAYS` | `7` | Look at PRs updated in the last N days. |
| `GITHUB_TOKEN` | none | Optional. Raises the GitHub API rate limit. All GitHub calls only read. |
| `DEBUG_RUNS` | `false` | When `true`, logs the messages and tools OpenBot sends on each run. |
| `MODEL_CONTEXT_TOKENS` | `400000` | The context size the Bots report to OpenBot. |

## Known limits, and why the design is like this

Each of these was learned from a failed run.

- **Handoffs are one-way.** When one Bot sends `message_bot` to another, OpenBot does not wake the
  first Bot when the answer arrives. So the Product Manager does not wait for the Engineer's reply.
  Instead, the Engineer writes each verdict into memory on the server (`verdicts.py`), and the
  Product Manager's `wait_for_review` tool reads that memory until the review is marked done.
- **A Bot can hand off at most 3 times in one run.** That is why the Product Manager sends one
  message for the whole review, not one message per PR. One run uses 2 handoffs: one to the
  Engineer and one to the Reporter.
- **Exactly one Cloud Run instance.** The verdicts and the ADK sessions are kept in memory, so every
  Bot's run must reach the same process. Do not raise `--max-instances` above 1. A restart or a new
  deploy during a review loses that review.
- **The board is drawn with `generateSandboxedUi`.** A2UI stacks the three lanes on top of each
  other, and a Playground component is cut off at 200 pixels and cannot open links. The board code
  is in `google-adk/src/pr_review/board/` (a standalone copy for OpenBot's component gallery is in
  `openbot-component/`). The board must be drawn in the same run that started the review, because
  later runs have no browser and `generateSandboxedUi` is not offered there.
- **The OpenBot computer has 5 GiB of disk and is shared.** The Engineer checks free space before
  each clone, deletes old clones and removes each clone when it is done.
- **There is no pnpm on the OpenBot computer** and global installs are not allowed. The Engineer
  runs pnpm as `npx --yes pnpm@10`.
- **FAIL means the PR is at fault.** If a check fails while CI on GitHub is green, the Engineer marks
  FAIL only when the error is in files the PR changed. Otherwise it marks BLOCKED.
- **No automated tests yet.** There are no unit tests in this repo. Checks so far were manual runs.

## Results so far

- **On OpenAI gpt-5.5:** one full review of `Shubhamsaboo/awesome-llm-apps` tested 10 PRs in about
  10 minutes. 9 were ready to merge and 1 failed because of a packaging problem in the PR. The
  board, the sheet and the Notion page all worked.
- **On Gemini 4 Neon:** a single short call works locally and on Cloud Run (both answered "Hi"). A
  full review on Gemini 4 Neon has **not been tested end to end yet**.

## What to do next

- [ ] Test the full review again on your end with Gemini 4 Neon. The earlier full run was on gpt-5.5, so this is the first full run on Gemini. Create the three Bots, send "Run this week's PR review." and check the board, the sheet and the Notion page.
- [ ] Open a PR to https://github.com/Shubhamsaboo/awesome-llm-apps with a clear README: how it works, what each Bot does, how to set it up with OpenBot, and the video.
