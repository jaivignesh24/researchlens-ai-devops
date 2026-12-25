param(
    [ValidateSet("up", "up-dev", "down", "status", "logs", "smoke", "validate")]
    [string]$Action = "up",
    [string]$EmbedBackend = "hash",
    [string]$NginxPort = "80"
)

$ErrorActionPreference = "Stop"
$env:EMBED_BACKEND = $EmbedBackend
$env:NGINX_PORT = $NginxPort

switch ($Action) {
    "validate" {
        python scripts/validate_project.py
    }
    "up" {
        docker compose up --build -d
        docker compose ps
    }
    "up-dev" {
        docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
    }
    "down" {
        docker compose down
    }
    "status" {
        docker compose ps
    }
    "logs" {
        docker compose logs -f
    }
    "smoke" {
        python scripts/smoke_test.py --base-url http://127.0.0.1:8000 --wait-seconds 60
    }
}
