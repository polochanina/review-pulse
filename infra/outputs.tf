output "repository_url" {
  description = "Where `docker push` sends the image."
  value       = aws_ecr_repository.app.repository_url
}

output "app_url" {
  description = "The public address of the demo."
  value       = aws_ecs_express_gateway_service.app.ingress_paths[0].endpoint # already starts with https://
}
