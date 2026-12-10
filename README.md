# pr-review-openbot

An AI team in [OpenBot](https://open.bot) that tests the most recent pull requests on a GitHub repo
(default: `CopilotKit/CopilotKit`, the 30 most recently updated open PRs of the last 7 days) and
turns the results into a review board.

The same three-Bot team, built twice:

| Folder | Framework | Model |
|---|---|---|
| `google-adk/` | Google ADK + `ag-ui-adk` | OpenAI `gpt-5.5` through LiteLLM |
| `google-antigravity/` | Google Antigravity SDK + `ag-ui-antigravity` | Gemini (`gemini-4-hydrogen`) on Agent Platform, keyless |

Each folder is one Cloud Run service with three AG-UI endpoints, one per Bot:

- `/chief`: **Chief of Staff**. Leads the other two: lists the PRs, hands each one to the Tester (`message_bot`), then sends all results to the Reporter.
- `/tester`: **Tester**. Clones the PR on its OpenBot computer and runs type checks, tests, build and lint for the packages it touches.
- `/reporter`: **Reporter**. Shows the results as an interactive table, saves them as a sheet artifact, and writes a Notion page when Notion is connected.

Every request needs the Bot's Key (`Authorization: Bearer <key>`); `/health` is open.

## Run locally

```bash
cd google-adk            # or google-antigravity
cp .env.example .env     # fill in the values
uv sync
set -a; . ./.env; set +a
uv run uvicorn pr_review.server:app --port 8000
```

## Deploy

```bash
./google-adk/deploy.sh
./google-antigravity/deploy.sh
```

Both run `gcloud run deploy --source .` with one instance, the keys in Secret Manager and the Cloud
Run invoker check off (OpenBot sends the Bot's Key, not a Google token).

## Set up in OpenBot

For each folder, create three Bots (New Bot > Bring your own agent > Google ADK or Google
Antigravity), with the service URL plus `/chief`, `/tester` and `/reporter`, and `Bearer <key>` in
the Key field. Then on the Chief's Setup page, under **Bots it can ask**, add its Tester and
Reporter. Connect Notion under Apps for the Reporter's Notion page.
