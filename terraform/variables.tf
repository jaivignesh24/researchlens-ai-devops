variable "aws_region" {
  description = "AWS region for deployment"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  description = "Project tag prefix"
  type        = string
  default     = "researchlens-ai"
}

variable "environment" {
  description = "Target deployment environment"
  type        = string
  default     = "academic-demo"
}

variable "instance_type" {
  description = "EC2 instance size"
  type        = string
  default     = "t3.medium"
}

variable "key_pair_name" {
  description = "Existing AWS EC2 key pair name for SSH"
  type        = string
}

variable "repo_url" {
  description = "Git URL of this repository to deploy"
  type        = string
}

variable "allowed_http_cidrs" {
  description = "CIDRs permitted to access HTTP/HTTPS"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_admin_cidrs" {
  description = "CIDRs permitted to access SSH and Grafana (set to your IP/32)"
  type        = list(string)
}

variable "dockerhub_username" {
  description = "Optional Docker Hub username to pull prebuilt images instead of building on EC2"
  type        = string
  default     = ""
}
