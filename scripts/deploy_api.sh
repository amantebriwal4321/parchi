#!/usr/bin/env bash
# Package and deploy the backend stack. Works with plain AWS CLI; `sam deploy` works too.
set -euo pipefail
cd "$(dirname "$0")/.."
BUCKET=${ARTIFACT_BUCKET:?set ARTIFACT_BUCKET to an S3 bucket for Lambda zips}
aws cloudformation package --template-file template.yaml --s3-bucket "$BUCKET" --s3-prefix parchi --output-template-file /tmp/parchi-packaged.yaml >/dev/null
aws cloudformation deploy --template-file /tmp/parchi-packaged.yaml --stack-name "${STACK:-parchi}" --capabilities CAPABILITY_IAM CAPABILITY_AUTO_EXPAND --no-fail-on-empty-changeset
aws cloudformation describe-stacks --stack-name "${STACK:-parchi}" --query 'Stacks[0].Outputs' --output table
