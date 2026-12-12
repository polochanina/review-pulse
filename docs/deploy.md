# Deploying the public demo to AWS

One container (Streamlit UI + API + SQLite) on **ECS Express Mode**, built with Terraform. Cost: about $50–65 a month.
Visitors see the dashboard; chat, reports and drafts use the visitor's own Anthropic API key.

```
laptop ── docker push ──► ECR (image)
                            │
browser ── https ──► load balancer ──► container (Streamlit + API + SQLite) ──► Anthropic API
 (own key)                                  logs ──► CloudWatch                  (visitor's key)
```

## What is in the cloud copy
- `PUBLIC_DEMO=true`: imports, tagging and review edits are switched off (UI and API).
- `AS_OF` is fixed to the snapshot date, so the "last 30 days" views stay filled.
- The server holds no Anthropic key. Each browser session sends its own in an `X-Anthropic-Key` header to the API
  inside the container; it is never stored or logged (`llm.user_api_key`).
- The database is `deploy/reviews.db`, made by `ops/anonymize_db.py`: author column removed, review ids hashed, owner replies
  replaced by a placeholder. Names mentioned inside review text are left as they are (the text is public on Google
  Maps; POC decision), so reviewers are not untraceable.
- Reports, drafts and prompt changes made online are visible to everyone and are lost on restart.

## Deploy
Needs: `aws login`, Docker, Terraform.

```bash
# 1. the database without authors, with hashed ids and owner replies removed (review text is kept as is)
python ops/anonymize_db.py

# 2. configuration: the address that gets the budget alert (infra/terraform.tfvars is git-ignored)
echo 'budget_email = "you@example.com"' > infra/terraform.tfvars

# 3. create only the image repository first
cd infra
terraform init
terraform apply -target=aws_ecr_repository.app -target=aws_ecr_lifecycle_policy.app
cd ..

# 4. build and push (a new tag every time; ECR tags are immutable)
TAG=$(date +%Y%m%d-%H%M)
REPO=$(terraform -chdir=infra output -raw repository_url)
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "${REPO%%/*}"
docker build -t "$REPO:$TAG" .
docker push "$REPO:$TAG"

# 5. create everything else, then open the printed address
cd infra
terraform plan  -var "image_tag=$TAG"
terraform apply -var "image_tag=$TAG"
terraform output app_url
```

(In PowerShell 5.1, run the `docker login` line from Git Bash: piping into `--password-stdin` is unreliable there.)

## Update the app
Repeat steps 1 (if the data changed), 4 and 5 with a new `TAG`.

## Look at the logs
```bash
aws logs tail /ecs/reviewpulse --follow --region us-east-1
```

## Tear down
```bash
cd infra && terraform destroy -var "image_tag=$TAG"
```
Then check in the AWS console (EC2 → Load Balancers, region us-east-1) that no load balancer is left: it is the
biggest cost item.
