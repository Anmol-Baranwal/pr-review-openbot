# Handoff: PR review team for OpenBot

For Jerel. This file explains what the project is, how to run it locally or deploy your own copy, how
to set it up in OpenBot, what its limits are, and what to do next.

## What this is

This is a team of three AI agents (OpenBot calls them Bots) that reviews the open pull requests of
one GitHub repo once a week. You send one message to the Product Manager Bot. The Engineer Bot then
finds the week's most important PRs, clones each one on OpenBot's computer, runs its tests, lint or
build, and gives each PR a verdict. The Tester Bot saves the results as a sheet and a Notion page,
and the Product Manager shows a review board in the chat. The agents are written in Python with
Google ADK, speak the AG-UI protocol, run on Gemini 4 Neon with a Gemini API key, and run as one
service (one Cloud Run service when deployed). OpenBot (https://open.bot) connects to them as "Bring your own agent > Google
ADK" Bots.

## The three Bots

All three Bots live in one service. Each one has its own URL path.

| Bot | Path | What it does |
|---|---|---|
| Product Manager | `/product-manager` | Runs the team. It sends one message to the Engineer, waits until the Engineer is finished, sends the verdicts to the Tester, and shows the review board in the chat. It never tests anything itself. |
| Engineer | `/engineer` | Does the testing. It lists the week's PRs, and for each PR it clones the code on its OpenBot computer, runs the checks that fit the files the PR changed, and records a verdict: PASS, FAIL or BLOCKED. It never comments on, approves or changes anything on GitHub. |
| Tester | `/tester` | Writes the results down. It creates a sheet artifact in OpenBot and a new Notion page with the same results. It never changes a verdict. |

Old paths, still work: `/chief` serves the Product Manager and `/reporter` serves the Tester, so Bots
that were set up with the old paths keep working.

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
8. The Product Manager calls `message_bot` to the Tester Bot with one line per PR. The Tester
   creates the sheet artifact and the Notion page.
9. The Product Manager calls `pr_board_ui` with the verdicts, then calls OpenBot's
   `generateSandboxedUi` with the four fields that `pr_board_ui` returned. The board appears in the
   chat with three lanes: Ready to merge (PASS), Needs a look (FAIL) and Couldn't test (BLOCKED).
10. The Product Manager ends with the PR links and a one line summary.

## How to run it locally

OpenBot Desktop can reach `localhost`, so you can test a local server with it. OpenBot Cloud cannot
reach your laptop. For OpenBot Cloud, deploy your own copy to Cloud Run (next section).

```bash
cd google-adk
cp .env.example .env
# In .env: set OPENBOT_AGENT_KEY (for example the output of `openssl rand -hex 32`)
# and GEMINI_API_KEY. Keep ADK_MODEL=gemini-4-neon.
uv sync
set -a; . ./.env; set +a
uv run uvicorn pr_review.server:app --port 8000
```

Then check it: `curl localhost:8000/health`.

The model is Gemini 4 Neon with a Gemini API key from Google AI Studio
(https://aistudio.google.com/apikey). Do not set `GOOGLE_GENAI_USE_ENTERPRISE` or
`GOOGLE_GENAI_USE_VERTEXAI`: with either one set to `true`, the calls go to Vertex AI instead of
using the key.

## How to deploy your own copy to Cloud Run

You need the `gcloud` CLI, a Google Cloud project with billing on, and a `.env` file in
`google-adk/` with `OPENBOT_AGENT_KEY` and `GEMINI_API_KEY` set.

```bash
gcloud auth login
cd google-adk
PROJECT=your-project-id SERVICE=pr-review-adk \
  PR_REPO=Shubhamsaboo/awesome-llm-apps PR_LIMIT=10 PR_DAYS=7 ./deploy.sh
```

The script:

1. turns on the Cloud Run, Cloud Build, Artifact Registry and Secret Manager APIs;
2. creates a service account named after the service;
3. stores `OPENBOT_AGENT_KEY` and `GEMINI_API_KEY` from `.env` in Secret Manager (it never prints
   them) and gives the service account access to both. The Gemini key goes in the secret
   `gemini-api-key` (change the name with `GEMINI_SECRET`). If `.env` has no `GEMINI_API_KEY`, the
   script uses the key already stored in that secret and does not change it;
4. builds and deploys the service with one instance and the Cloud Run invoker check turned off
   (OpenBot sends the Bot Key, not a Google token, and every Bot path checks that key);
5. prints the service URL and the result of `/health`.

The first deploy takes about 5 minutes. Run it again after every code change.

To read the Bot Key without printing it to your screen history, put it in a shell variable:

```bash
KEY=$(gcloud secrets versions access latest --secret=pr-review-adk-agent-key --project=your-project-id)
```

## How to set it up in OpenBot

1. Create three Bots. For each one: **New Bot > Bring your own agent > Google ADK**.
   - Name: Product Manager. URL: `<service URL>/product-manager`.
   - Name: Engineer. URL: `<service URL>/engineer`.
   - Name: Tester. URL: `<service URL>/tester`.
   - In the **Key** field of each Bot, enter `Bearer <key>`, where `<key>` is the value of
     `OPENBOT_AGENT_KEY`.
2. Open the Product Manager's **Setup** page. Under **Bots it can ask**, add the Engineer and the
   Tester. Without this, the Product Manager cannot send them messages and will say so.
3. Open the Tester's **Apps** and connect Notion, so the Tester can create its page.
4. Go to **Settings > Approvals > Ask before** and choose **Risky changes**. With a stricter setting,
   every handoff between Bots waits for you to click approve.
5. Open a chat with the Product Manager and send: "Run this week's PR review."

The Product Manager finds the other Bots by their names in OpenBot. Keep the names Engineer and
Tester.

To run the review every week, ask the Product Manager to run it weekly. It creates an OpenBot
routine for Sunday 22:00 in your time zone.

## Settings

All settings are environment variables. `deploy.sh` sets them on Cloud Run. For local runs they come
from `.env`.

| Variable | Default | What it does |
|---|---|---|
| `OPENBOT_AGENT_KEY` | none, required | The Bot Key. OpenBot sends `Bearer <this>`. The server refuses to start without it. |
| `GEMINI_API_KEY` | none, required | A Gemini API key from Google AI Studio (https://aistudio.google.com/apikey). On Cloud Run it comes from Secret Manager. |
| `ADK_MODEL` | `gemini-4-neon` | The Gemini model id. ADK calls it with its own Gemini support. |
| `PR_REPO` | `CopilotKit/CopilotKit` | The repo to review, as `owner/name`. |
| `PR_LIMIT` | `5` | The most PRs in one review. |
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
  Engineer and one to the Tester.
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
- **Every tool call gets a result before it goes to Gemini.** When the Tester calls several OpenBot
  tools at once, the next run can come back with a result for only some of them. ADK then drops the
  calls without a result, and Gemini 4 rejects the request ("400 Request contains an invalid
  argument"). `fill_missing_tool_results` in `openbot.py` adds a short placeholder result for each
  missing one, so the calls and results stay paired.
- **No automated tests yet.** There are no unit tests in this repo. Checks so far were manual runs.

## Results so far

We ship on Gemini 4 Neon, as Shubham asked.

- **Gemini 4 Neon (Dec 16):** the Engineer tested 10 PRs of `Shubhamsaboo/awesome-llm-apps` in about
  15 minutes (9 PASS, 1 BLOCKED by a dependency conflict that was already in that app). The Tester
  then failed every time, until the fix described above. After the fix, a full review of 3 PRs ran
  end to end: handoffs, verdicts, the sheet and the Notion page all worked.
- **Known issue:** in that run the Product Manager skipped `pr_board_ui` and wrote a list of PR links
  instead of the board. If you see that, make step 4 of its instructions in `roles.py` stricter.

Tested on gpt-5.5 earlier (Dec 10).

## What to do next

- [ ] Test the full review on your end with Gemini 4 Neon (all 10 PRs). Create the three Bots, send "Run this week's PR review." and check the board, the sheet and the Notion page.
- [ ] Open a PR to https://github.com/Shubhamsaboo/awesome-llm-apps with a clear README: how it works, what each Bot does, how to set it up with OpenBot, and the video.
