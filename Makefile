.PHONY: help validate test lint build up up-dev down logs ps smoke k8s-dry-run k8s-apply k8s-delete clean

PYTHON ?= python3
COMPOSE ?= docker compose

help: ## Show available DevOps targets
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-16s %s\n", $$1, $$2}'

validate: ## Run static validation across Python, YAML, JSON, and monitoring metrics
	$(PYTHON) scripts/validate_project.py

test: ## Run pytest suite with coverage
	cd research_lens && $(PYTHON) -m pytest --cov=app --cov-report=term-missing

lint: ## Run ruff linter and bandit security scan
	cd research_lens && $(PYTHON) -m ruff check app tests
	cd research_lens && $(PYTHON) -m bandit -r app -ll -q

build: ## Build backend and frontend container images
	$(COMPOSE) build

up: ## Start full stack (backend, frontend, nginx, prometheus, grafana)
	$(COMPOSE) up --build -d

up-dev: ## Start stack with hot-reload dev override
	$(COMPOSE) -f docker-compose.yml -f docker-compose.dev.yml up --build

down: ## Stop and remove containers
	$(COMPOSE) down

logs: ## Follow container logs
	$(COMPOSE) logs -f

ps: ## Show container status and health
	$(COMPOSE) ps

smoke: ## Run live end-to-end HTTP smoke test against http://localhost:8000
	$(PYTHON) scripts/smoke_test.py --base-url http://localhost:8000

k8s-dry-run: ## Render and client-side validate Kustomize manifests
	kubectl kustomize k8s
	kubectl apply --dry-run=client -k k8s

k8s-apply: ## Deploy ResearchLens-AI to the current Kubernetes cluster
	kubectl apply -k k8s

k8s-delete: ## Remove ResearchLens-AI resources from Kubernetes
	kubectl delete -k k8s

clean: ## Stop stack and remove local caches/volumes (destructive for stored reports)
	$(COMPOSE) down -v --remove-orphans
	rm -rf research_lens/.pytest_cache research_lens/.ruff_cache research_lens/htmlcov research_lens/.coverage
