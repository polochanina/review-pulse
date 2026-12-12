# Step 2: AWS deployment plan

**Status:** this is a plan for review. Nothing is provisioned yet.

**Goal:** run the same containers on AWS for about $10–25 a month. Bedrock replaces the Anthropic API. Terraform owns all infrastructure, and GitHub Actions deploys through OIDC with no stored AWS keys.

## Target architecture

```
                         ┌──────────────────────── VPC (2 AZs) ─────────────────────────┐
 Internet ─► ALB ──────► │ ECS Fargate service: ui (Streamlit :8501)                     │
  (HTTPS, optional        │ ECS Fargate service: agent (:8002)   ── Bedrock (Claude)      │
   Cognito auth)          │ ECS Fargate service: ingestion (:8001) ─► S3 raw bucket      │
                          │                                         └► SQS reviews + DLQ  │
                          │ ECS Fargate service: worker (no port) ◄── SQS                 │
                          │ RDS PostgreSQL db.t4g.micro (private subnets)                 │
                          └────────────────────────────────────────────────────────────────┘
 Secrets Manager: OUTSCRAPER_API_KEY, LANGFUSE keys, DB password      ECR: reviewpulse image
 CloudWatch Logs + alarm on DLQ depth > 0      Budget alarm at $25      EventBridge: daily /ingest
```

**Why ECS Fargate and not Lambda or EKS:**
- Fargate runs the existing image unchanged, with one task definition per service.
- The worker is a long-poll loop. It could later become a Lambda with an SQS trigger, a good topic to discuss as a trade-off.
- EKS is overkill for 4 services. Mention that the job description lists basic Kubernetes, and that the same image would run as Deployments there.

**Service mapping, local → AWS:**

| Local | AWS | Code change |
|---|---|---|
| LocalStack SQS + S3 | SQS (+DLQ redrive), S3 | none: drop `AWS_ENDPOINT_URL`; the task role grants access |
| Postgres container | RDS PostgreSQL 16 | `DATABASE_URL` comes from Secrets Manager |
| Anthropic API | Bedrock | `LLM_PROVIDER=bedrock`, with the model ids verified (see the open questions) |
| docker compose | ECS services + ALB | none |
| `.env` | Secrets Manager + task env | none |

## Terraform layout (`infra/`)

- `main.tf`: providers; S3 backend for state (bucket and DynamoDB lock created once with a bootstrap script).
- `network.tf`: VPC with public and private subnets. To save cost there is **no NAT gateway**: ECS tasks run in public subnets with public IPs, and security groups only allow traffic from the ALB. RDS sits in private subnets.
- `data.tf`:
  - S3 raw bucket (versioning, SSE, block public access);
  - SQS queue + DLQ (`maxReceiveCount=3`, visibility 60s);
  - RDS instance.
- `ecr.tf`: the repository, with a lifecycle policy that keeps the last 10 images.
- `ecs.tf`: the cluster, 4 task definitions, 4 services and the ALB.
  - The ALB uses path routing (`/` → ui) and keeps agent and ingestion internal through Service Connect.
- `iam.tf`:
  - **Task role, least privilege:**
    - `bedrock:InvokeModel` and `InvokeModelWithResponseStream`, on the 2–3 model ARNs or inference profiles;
    - `sqs:SendMessage`, `ReceiveMessage`, `DeleteMessage` and `GetQueueUrl` on the queue;
    - `s3:PutObject` on the bucket;
    - `secretsmanager:GetSecretValue` on 3 secrets.
  - **Execution role:** ECR pull and logs.
  - **GitHub OIDC provider** plus a deploy role, limited to `repo:<user>/reviewpulse:ref:refs/heads/main`.
- `observability.tf`:
  - log groups with 14-day retention;
  - an alarm on `ApproximateNumberOfMessagesVisible` on the DLQ, sending to SNS email;
  - an AWS Budget at $25.
- `schedule.tf`: an EventBridge Scheduler rule that runs a daily ingestion, either as an ECS RunTask with the ingestion command or as an HTTP call.

## CI/CD (GitHub Actions)

1. On PR: lint, unit tests and the docker build (exists today). Run the eval gate on Bedrock through OIDC instead of an API key.
2. On merge to `main`:
   - `aws-actions/configure-aws-credentials` with OIDC;
   - build and push to ECR, tagged with the git sha;
   - `terraform plan`, then `apply` with the new image tag (manual approval through a GitHub environment);
   - `aws ecs wait services-stable`.
3. Terraform PRs: `terraform fmt -check`, `validate`, and a `plan` posted as a PR comment.

## Rollout order (about 2 evenings)

1. Enable Bedrock model access in the region. Verify the model ids with `aws bedrock list-foundation-models`, then run one call from your laptop with `LLM_PROVIDER=bedrock`.
2. Run Terraform for the data layer (S3, SQS, RDS) and the IAM roles. Point local services at real SQS/S3 to test the IAM policies early.
3. Set up ECR, ECS and the ALB, then push the first image by hand and confirm `/health`.
4. Set up GitHub OIDC and the deploy workflow.
5. Add the alarms, budget and the daily schedule. Re-run the evals on Bedrock and add a Bedrock column to the cost table.

## Cost estimate (eu-central-1, demo usage)

| Item | ≈ $/month |
|---|---|
| ALB | 18 (the biggest item; alternative: App Runner for ui+agent, or turn off between demos) |
| Fargate: 4 small tasks (0.25 vCPU / 0.5 GB) | 9–12 if always on; ~0 if scaled to 0 between demos |
| RDS db.t4g.micro + 20 GB | 13–15 (free tier eligible for 12 months on new accounts) |
| SQS, S3, Secrets Manager, CloudWatch | ~2 |
| Bedrock (Haiku tagging ~1k reviews, a few dozen agent/report calls) | < 2 |

**Cheapest viable variant for the interview:**
- `terraform apply` the day before and `terraform destroy` after, which costs a few dollars in total;
- or keep the data layer and scale the ECS services to 0.

## Open questions to settle before building

- **Region and model availability:**
  - Confirm that Claude Haiku 5.5 and Sonnet 5.5 are on Bedrock in eu-central-1, and whether cross-region inference profiles are needed (an `eu.`/`global.` prefix on the model id).
  - Anthropic's guidance prefers the **Bedrock Mantle** (Messages API) endpoint for current models. LangChain's `ChatBedrockConverse` uses the Converse API.
  - Verify that structured output (`method="json_schema"`) and tool use work through Converse for these models. If they don't, switch `llm.py` to `anthropic.AnthropicBedrockMantle` for the bedrock provider.
- **Auth for the UI:** use Cognito on the ALB or a simple shared password. The demo must not be open to the internet, because it holds scraped review data.
- **Optional SageMaker:** this is the backlog item. A serverless inference endpoint would serve a small multilingual sentiment model as a cheap baseline next to LLM tagging. It goes in Terraform as `aws_sagemaker_model`, `endpoint_configuration` (serverless) and `endpoint`.
