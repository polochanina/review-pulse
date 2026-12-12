variable "region" {
  type    = string
  default = "us-east-1"
}

variable "image_tag" {
  description = "Tag of the image pushed to ECR (a new one for every deploy, e.g. 20261211-1530)."
  type        = string
  default     = "initial"
}

variable "budget_email" {
  description = "Where the budget alert is sent. Put it in terraform.tfvars (git-ignored), not in a committed file."
  type        = string
}

variable "monthly_budget_usd" {
  description = "Monthly spend (USD) the alert is based on; mail goes out at 80% of it."
  type        = number
  default     = 80
}
