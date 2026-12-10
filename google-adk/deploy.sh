#!/usr/bin/env bash
# Deploy the ADK PR review team to Cloud Run. Reads OPENBOT_AGENT_KEY and OPENAI_API_KEY from .env (never printed).
set -euo pipefail
P=${PROJECT:-gen-lang-client-0728762102}; R=${REGION:-us-central1}; S=pr-review-adk
cd "$(dirname "$0")"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com --project $P --quiet
SA=$S@$P.iam.gserviceaccount.com
gcloud iam service-accounts describe $SA --project $P >/dev/null 2>&1 || gcloud iam service-accounts create $S --display-name="PR review team (ADK)" --project $P --quiet
secret() {  # name, .env variable
  gcloud secrets describe $1 --project $P >/dev/null 2>&1 || gcloud secrets create $1 --project $P --replication-policy=automatic --quiet
  grep "^$2=" .env | cut -d= -f2- | tr -d '\n' | gcloud secrets versions add $1 --data-file=- --project $P --quiet >/dev/null
  gcloud secrets add-iam-policy-binding $1 --member=serviceAccount:$SA --role=roles/secretmanager.secretAccessor --project $P --quiet >/dev/null
}
secret $S-agent-key OPENBOT_AGENT_KEY
secret $S-openai-key OPENAI_API_KEY
# One instance: in-memory ADK sessions must see every run of a thread (tool hand-backs included).
gcloud run deploy $S --source . --region $R --project $P --service-account $SA --no-invoker-iam-check \
  --set-secrets OPENBOT_AGENT_KEY=$S-agent-key:latest,OPENAI_API_KEY=$S-openai-key:latest \
  --set-env-vars ADK_MODEL=${ADK_MODEL:-openai/gpt-5.5},DEBUG_RUNS=${DEBUG_RUNS:-false},PR_LIMIT=${PR_LIMIT:-5},PR_DAYS=${PR_DAYS:-7},PR_REPO=${PR_REPO:-CopilotKit/CopilotKit} \
  --min-instances 1 --max-instances 1 --no-cpu-throttling --timeout 3600 --memory 1Gi --quiet
U=$(gcloud run services describe $S --region $R --project $P --format='value(status.url)')
echo "URL=$U"; curl -s "$U/health"; echo
