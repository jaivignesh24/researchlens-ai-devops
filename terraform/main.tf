# Optional IaC template: AWS EC2 host running the ResearchLens-AI Docker Compose stack.
# Review security group CIDRs and SSH key settings before running `terraform apply`.

terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

data "aws_ami" "ubuntu_2404" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

resource "aws_security_group" "researchlens_sg" {
  name        = "${var.project_name}-sg"
  description = "Security group for ResearchLens-AI web proxy and restricted admin access"

  ingress {
    description = "HTTP via Nginx reverse proxy"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = var.allowed_http_cidrs
  }

  ingress {
    description = "HTTPS"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = var.allowed_http_cidrs
  }

  ingress {
    description = "SSH administration (restrict to your IP)"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = var.allowed_admin_cidrs
  }

  ingress {
    description = "Grafana dashboard (restrict to admin CIDR)"
    from_port   = 3000
    to_port     = 3000
    protocol    = "tcp"
    cidr_blocks = var.allowed_admin_cidrs
  }

  egress {
    description = "Allow outbound package and container pulls"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}

resource "aws_instance" "researchlens_host" {
  ami                    = data.aws_ami.ubuntu_2404.id
  instance_type          = var.instance_type
  key_name               = var.key_pair_name
  vpc_security_group_ids = [aws_security_group.researchlens_sg.id]

  root_block_device {
    volume_size = 30
    volume_type = "gp3"
    encrypted   = true
  }

  metadata_options {
    http_tokens = "required" # Enforce IMDSv2
  }

  user_data = <<-EOF
    #!/usr/bin/env bash
    set -euo pipefail
    apt-get update -y
    apt-get install -y ca-certificates curl git
    curl -fsSL https://get.docker.com | sh
    systemctl enable --now docker
    usermod -aG docker ubuntu
    mkdir -p /opt/researchlens
    git clone "${var.repo_url}" /opt/researchlens/app
    chown -R ubuntu:ubuntu /opt/researchlens
    cd /opt/researchlens/app

    if [ ! -f .env ]; then
      cp research_lens/.env.example .env
      chmod 600 .env
      chown ubuntu:ubuntu .env
      sed -i 's/^EMBED_BACKEND=.*/EMBED_BACKEND=hash/' .env
      if [ -n "${var.dockerhub_username}" ]; then
        printf '\nBACKEND_IMAGE=%s/researchlens-backend:latest\nFRONTEND_IMAGE=%s/researchlens-frontend:latest\n' \
          "${var.dockerhub_username}" "${var.dockerhub_username}" >> .env
      fi
    fi

    if [ -n "${var.dockerhub_username}" ]; then
      su - ubuntu -c "cd /opt/researchlens/app && docker compose pull backend frontend && docker compose up -d --no-build"
    else
      su - ubuntu -c "cd /opt/researchlens/app && docker compose up --build -d"
    fi
  EOF

  tags = {
    Name        = "${var.project_name}-${var.environment}"
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
  }
}
