#!/usr/bin/env bash
# Push web/ to AWS Amplify Hosting as a manual deployment (no git hookup needed).
set -euo pipefail
APP_ID=${1:?amplify app id}
BRANCH=${2:-main}
cd "$(dirname "$0")/../web"
rm -f /tmp/parchi-web.zip && python3 -c "import shutil; shutil.make_archive('/tmp/parchi-web', 'zip', '.')"
read -r JOB URL < <(aws amplify create-deployment --app-id "$APP_ID" --branch-name "$BRANCH" --query '[jobId,zipUploadUrl]' --output text)
curl -sf -X PUT -H "Content-Type: application/zip" --upload-file /tmp/parchi-web.zip "$URL"
aws amplify start-deployment --app-id "$APP_ID" --branch-name "$BRANCH" --job-id "$JOB" --query 'jobSummary.status' --output text
for _ in $(seq 1 30); do
  S=$(aws amplify get-job --app-id "$APP_ID" --branch-name "$BRANCH" --job-id "$JOB" --query 'job.summary.status' --output text)
  [ "$S" = "SUCCEED" ] && echo "live: https://$BRANCH.$APP_ID.amplifyapp.com" && exit 0
  [ "$S" = "FAILED" ] && echo "deploy failed" && exit 1
  sleep 4
done
