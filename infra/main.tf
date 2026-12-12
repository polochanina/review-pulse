terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 6.23" # aws_ecs_express_gateway_service first shipped in 6.23
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project = "reviewpulse"
    }
  }
}

# --- Container registry: where `docker push` sends the image -----------------------------------

resource "aws_ecr_repository" "app" {
  name                 = "reviewpulse"
  image_tag_mutability = "IMMUTABLE" # every deploy gets a new tag
  force_delete         = true        # `terraform destroy` also removes the images
}

resource "aws_ecr_lifecycle_policy" "app" {
  repository = aws_ecr_repository.app.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "keep the last 5 images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 5 }
      action       = { type = "expire" }
    }]
  })
}

# --- Logs --------------------------------------------------------------------------------------

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/reviewpulse"
  retention_in_days = 14
}

# --- Permissions (IAM roles) -------------------------------------------------------------------

data "aws_iam_policy_document" "ecs_tasks_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "ecs_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs.amazonaws.com"]
    }
  }
}

# Execution role: lets ECS download the image from ECR and write logs.
resource "aws_iam_role" "execution" {
  name               = "reviewpulse-execution"
  assume_role_policy = data.aws_iam_policy_document.ecs_tasks_trust.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Infrastructure role: lets ECS create the load balancer, certificate and scaling rules for us.
resource "aws_iam_role" "infrastructure" {
  name               = "reviewpulse-infrastructure"
  assume_role_policy = data.aws_iam_policy_document.ecs_trust.json
}

resource "aws_iam_role_policy_attachment" "infrastructure" {
  role       = aws_iam_role.infrastructure.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
}

# --- The web app: ECS Express Mode creates the service, load balancer and https address -----------

resource "aws_ecs_cluster" "app" {
  name = "reviewpulse"
}

resource "aws_ecs_express_gateway_service" "app" {
  service_name            = "reviewpulse"
  cluster                 = aws_ecs_cluster.app.name
  execution_role_arn      = aws_iam_role.execution.arn
  infrastructure_role_arn = aws_iam_role.infrastructure.arn

  cpu               = "512"  # 0.5 vCPU
  memory            = "1024" # 1 GB
  health_check_path = "/_stcore/health"

  # The default network of the account (public subnets) is used when none are given.

  primary_container {
    image          = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    container_port = 8501

    aws_logs_configuration {
      log_group         = aws_cloudwatch_log_group.app.name
      log_stream_prefix = "app"
    }
  }

  # Exactly one copy: the database file and chat memory live inside the container.
  scaling_target {
    min_task_count = 1
    max_task_count = 1
    # AWS fills these in when they are left out, and the provider then reports an "inconsistent result".
    auto_scaling_metric       = "AVERAGE_CPU"
    auto_scaling_target_value = 60
  }

  wait_for_steady_state = true

  depends_on = [
    aws_iam_role_policy_attachment.execution,
    aws_iam_role_policy_attachment.infrastructure,
  ]
}

# --- Email when the bill passes the limit ------------------------------------------------------

resource "aws_budgets_budget" "monthly" {
  name         = "reviewpulse-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.budget_email]
  }
}
