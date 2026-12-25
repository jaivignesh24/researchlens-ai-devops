#!/usr/bin/env bash
# First-time bootstrap script for an Ubuntu 22.04/24.04 AWS EC2 instance.
# Installs Docker Engine + Docker Compose v2 and creates a locked-down .env file (chmod 600).
# Usage:
#   chmod +x scripts/ec2_setup.sh
#   ./scripts/ec2_setup.sh [dockerhub_username]
set -euo pipefail

DOCKERHUB_USER="${1:-}"

if ! command -v docker >/dev/null 2>&1; then
  echo "[1/4] Installing Docker Engine & Docker Compose plugin..."
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl git
  curl -fsSL https://get.docker.com | sudo sh
  sudo systemctl enable --now docker
  sudo usermod -aG docker "$USER"
  echo "Docker installed. Note: log out and back in once so your shell picks up the 'docker' group."
else
  echo "[1/4] Docker already installed: $(docker --version)"
fi

echo "[2/4] Verifying Docker Compose plugin..."
sudo docker compose version

echo "[3/4] Ensuring secure .env file exists..."
if [[ ! -f .env ]]; then
  cp research_lens/.env.example .env
  chmod 600 .env
  sed -i 's/^EMBED_BACKEND=.*/EMBED_BACKEND=hash/' .env
  if [[ -n "${DOCKERHUB_USER}" ]]; then
    {
      echo ""
      echo "BACKEND_IMAGE=${DOCKERHUB_USER}/researchlens-backend:latest"
      echo "FRONTEND_IMAGE=${DOCKERHUB_USER}/researchlens-frontend:latest"
    } >> .env
  fi
  echo "Created .env with mode 600. Edit it with: nano .env (add GEMINI_API_KEY and change GRAFANA_ADMIN_PASSWORD)."
else
  chmod 600 .env
  echo ".env already exists (permissions tightened to 600)."
fi

echo "[4/4] Next steps:"
if [[ -n "${DOCKERHUB_USER}" ]]; then
  echo "  1. Edit secrets:   nano .env"
  echo "  2. Pull & start:   docker compose pull backend frontend && docker compose up -d --no-build"
else
  echo "  1. Edit secrets:   nano .env"
  echo "  2. Build & start:  docker compose up --build -d"
fi
echo "  3. Check health:   docker compose ps && curl -sf http://127.0.0.1/api/health"
