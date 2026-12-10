#!/usr/bin/env bash
# Deploy the Antigravity PR review team to Cloud Run. Gemini through Agent Platform with the service
# account (no model key). Reads OPENBOT_AGENT_KEY from .env (never printed).
set -euo pipefail
P=${PROJECT:-gen-lang-client-0728762102}; R=${REGION:-us-central1}; S=${SERVICE:-pr-review-antigravity}
cd "$(dirname "$0")"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com aiplatform.googleapis.com --project $P --quiet
SA=pr-review-ag@$P.iam.gserviceaccount.com
gcloud iam service-accounts describe $SA --project $P >/dev/null 2>&1 || gcloud iam service-accounts create pr-review-ag --display-name="PR review team (Antigravity)" --project $P --quiet
gcloud projects add-iam-policy-binding $P --member=serviceAccount:$SA --role=roles/aiplatform.user --condition=None --quiet >/dev/null
gcloud secrets describe $S-agent-key --project $P >/dev/null 2>&1 || gcloud secrets create $S-agent-key --project $P --replication-policy=automatic --quiet
grep '^OPENBOT_AGENT_KEY=' .env | cut -d= -f2- | tr -d '\n' | gcloud secrets versions add $S-agent-key --data-file=- --project $P --quiet >/dev/null
gcloud secrets add-iam-policy-binding $S-agent-key --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor --project $P --quiet >/dev/null
# One instance with CPU always on: the adapter keeps live harness sessions and parked tool calls in memory.
gcloud run deploy $S --source . --region $R --project $P --service-account $SA --no-invoker-iam-check \
  --set-secrets OPENBOT_AGENT_KEY=$S-agent-key:latest \
  --set-env-vars GOOGLE_GENAI_USE_ENTERPRISE=true,GOOGLE_CLOUD_PROJECT=$P,GOOGLE_CLOUD_LOCATION=${LOC:-global},ANTIGRAVITY_MODEL=${ANTIGRAVITY_MODEL:-gemini-4-hydrogen},PR_LIMIT=${PR_LIMIT:-5},PR_DAYS=${PR_DAYS:-7},PR_REPO=${PR_REPO:-CopilotKit/CopilotKit},REVIEW_STATE_URL=${REVIEW_STATE_URL:-} \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --timeout 3600 --memory 2Gi --quiet
U=$(gcloud run services describe $S --region $R --project $P --format='value(status.url)')
echo "URL=$U"; curl -s "$U/health"; echo
