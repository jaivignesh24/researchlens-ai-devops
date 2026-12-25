output "instance_id" {
  description = "EC2 instance ID"
  value       = aws_instance.researchlens_host.id
}

output "public_ip" {
  description = "Public IP address of the ResearchLens-AI host"
  value       = aws_instance.researchlens_host.public_ip
}

output "app_url" {
  description = "ResearchLens-AI web UI URL (via Nginx)"
  value       = "http://${aws_instance.researchlens_host.public_ip}"
}

output "api_health_url" {
  description = "Backend health check URL (via Nginx)"
  value       = "http://${aws_instance.researchlens_host.public_ip}/api/health"
}

output "grafana_url" {
  description = "Grafana dashboard URL (accessible only from allowed_admin_cidrs)"
  value       = "http://${aws_instance.researchlens_host.public_ip}:3000"
}
