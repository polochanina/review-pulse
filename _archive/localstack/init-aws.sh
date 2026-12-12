#!/bin/bash
# Runs inside LocalStack when it is ready. Mirrors what Terraform will create on real AWS (step 2).
set -euo pipefail

awslocal s3 mb s3://reviewpulse-raw || true

DLQ_URL=$(awslocal sqs create-queue --queue-name reviewpulse-reviews-dlq --query QueueUrl --output text)
DLQ_ARN=$(awslocal sqs get-queue-attributes --queue-url "$DLQ_URL" --attribute-names QueueArn \
  --query Attributes.QueueArn --output text)

awslocal sqs create-queue --queue-name reviewpulse-reviews --attributes "{
  \"VisibilityTimeout\": \"60\",
  \"ReceiveMessageWaitTimeSeconds\": \"10\",
  \"RedrivePolicy\": \"{\\\"deadLetterTargetArn\\\":\\\"${DLQ_ARN}\\\",\\\"maxReceiveCount\\\":\\\"3\\\"}\"
}"

echo "ReviewPulse LocalStack resources ready"
