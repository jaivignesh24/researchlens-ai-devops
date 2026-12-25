#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-up}"
EMBED_BACKEND="${EMBED_BACKEND:-hash}"
NGINX_PORT="${NGINX_PORT:-80}"

export EMBED_BACKEND NGINX_PORT

case "${ACTION}" in
  validate)
    python3 scripts/validate_project.py
    ;;
  up)
    docker compose up --build -d
    docker compose ps
    ;;
  up-dev)
    docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
    ;;
  down)
    docker compose down
    ;;
  status)
    docker compose ps
    ;;
  logs)
    docker compose logs -f
    ;;
  smoke)
    python3 scripts/smoke_test.py --base-url http://127.0.0.1:8000 --wait-seconds 60
    ;;
  rollback)
    PREV_TAG="${2:-}"
    if [[ -z "${PREV_TAG}" ]]; then
      echo "Usage: ./scripts/deploy.sh rollback <app-version-tag>" >&2
      exit 1
    fi
    APP_VERSION="${PREV_TAG}" docker compose up -d --no-build backend frontend
    docker compose ps
    ;;
  *)
    echo "Usage: ./scripts/deploy.sh {validate|up|up-dev|down|status|logs|smoke|rollback <tag>}" >&2
    exit 1
    ;;
esac
