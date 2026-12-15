#!/usr/bin/env bash
# Deploy the ADK PR review team to Cloud Run in your own Google Cloud project.
# Usage: PROJECT=your-project-id ./deploy.sh
# Reads OPENBOT_AGENT_KEY and GEMINI_API_KEY from .env (never printed) and keeps them in Secret Manager.
# The model is Gemini (ADK_MODEL, default gemini-4-neon) called with a Gemini API key from Google AI Studio.
# If .env has no GEMINI_API_KEY, the script uses the secret that already exists (GEMINI_SECRET).
set -euo pipefail
P=${PROJECT:?Set PROJECT to your Google Cloud project id}
R=${REGION:-us-central1}; S=${SERVICE:-pr-review-adk}
M=${ADK_MODEL:-gemini-4-neon}
GEMINI_SECRET=${GEMINI_SECRET:-gemini-api-key}
cd "$(dirname "$0")"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com --project "$P" --quiet
SA=$S@$P.iam.gserviceaccount.com
gcloud iam service-accounts describe "$SA" --project "$P" >/dev/null 2>&1 || gcloud iam service-accounts create "$S" --display-name="PR review team (ADK)" --project "$P" --quiet
env_value() {  # the value of a .env variable, empty if missing
  [[ -f .env ]] || return 0
  grep "^$1=" .env | tail -n 1 | cut -d= -f2- | sed -E -e 's/[[:space:]]+#.*$//' -e 's/^["'\'']//' -e 's/["'\'']$//' | tr -d '\r\n' || true
}
secret() {  # secret name, .env variable
  local value; value=$(env_value "$2")
  if gcloud secrets describe "$1" --project "$P" >/dev/null 2>&1; then
    # Add a version only when .env has a value that differs from the stored one.
    if [[ -n $value ]] && [[ $value != "$(gcloud secrets versions access latest --secret="$1" --project "$P" 2>/dev/null || true)" ]]; then
      printf %s "$value" | gcloud secrets versions add "$1" --data-file=- --project "$P" --quiet >/dev/null
    fi
  else
    [[ -n $value ]] || { echo "Set $2 in .env (secret $1 does not exist yet)." >&2; exit 1; }
    gcloud secrets create "$1" --project "$P" --replication-policy=automatic --quiet
    printf %s "$value" | gcloud secrets versions add "$1" --data-file=- --project "$P" --quiet >/dev/null
  fi
  gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:$SA" --role=roles/secretmanager.secretAccessor --project "$P" --quiet >/dev/null
}
secret "$S-agent-key" OPENBOT_AGENT_KEY
secret "$GEMINI_SECRET" GEMINI_API_KEY
# One instance: in-memory ADK sessions and the shared verdicts must see every run of every Bot.
# --set-env-vars and --set-secrets replace the whole list, so no old Vertex AI setting is left behind.
gcloud run deploy "$S" --source . --region "$R" --project "$P" --service-account "$SA" --no-invoker-iam-check \
  --set-secrets "OPENBOT_AGENT_KEY=$S-agent-key:latest,GEMINI_API_KEY=$GEMINI_SECRET:latest" \
  --set-env-vars "ADK_MODEL=$M,DEBUG_RUNS=${DEBUG_RUNS:-false},PR_LIMIT=${PR_LIMIT:-5},PR_DAYS=${PR_DAYS:-7},PR_REPO=${PR_REPO:-CopilotKit/CopilotKit}" \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --timeout 3600 --memory 1Gi --quiet
U=$(gcloud run services describe "$S" --region "$R" --project "$P" --format='value(status.url)')
echo "URL=$U"; curl -s "$U/health"; echo
