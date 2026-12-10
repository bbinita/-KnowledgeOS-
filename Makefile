SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help up down logs backend worker frontend migrate makemigrations test lint format build smoke superuser evaluate evaluate-quality reingest prod-up prod-down prod-logs backup

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

up: ## Start PostgreSQL + Redis (isolated knowledgeos project)
	docker compose up -d

down: ## Stop infrastructure (keeps volumes)
	docker compose down

logs: ## Follow infrastructure logs
	docker compose logs -f

backend: ## Run Django dev server on 127.0.0.1:8000
	cd backend && uv run python manage.py runserver 127.0.0.1:8000

worker: ## Run the Celery worker (ingestion, summaries, research)
	cd backend && uv run celery -A config worker -l info

frontend: ## Run Vite dev server on 127.0.0.1:5173
	cd frontend && npm run dev

migrate: ## Apply database migrations
	cd backend && uv run python manage.py migrate

makemigrations: ## Generate migrations after model changes
	cd backend && uv run python manage.py makemigrations

test: ## Run the backend test suite
	cd backend && uv run pytest

lint: ## Check Python style and formatting
	cd backend && uv run ruff check . && uv run ruff format --check .

format: ## Auto-fix and format Python code
	cd backend && uv run ruff check --fix . && uv run ruff format .

build: ## Type-check and build the frontend
	cd frontend && npm run build

smoke: ## End-to-end HTTP smoke test (servers must be running)
	./scripts/smoke_test.sh

superuser: ## Create a Django admin user
	cd backend && uv run python manage.py createsuperuser

evaluate: ## Measure retrieval on the hand-checked dataset
	cd backend && uv run python manage.py evaluate_retrieval --top-k 5

evaluate-quality: ## Stored retrieval + answer evaluation (provider calls)
	cd backend && uv run python manage.py evaluate_quality --answers --sleep 3 --top-k 5

reingest: ## Re-process all ready documents (chunking/embedding changes)
	cd backend && uv run python manage.py reingest_documents --include-ready

prod-up: ## Start the production-like stack on 127.0.0.1:8080
	docker compose -f docker-compose.prod.yml up -d --build

prod-down: ## Stop the production-like stack (keeps volumes)
	docker compose -f docker-compose.prod.yml down

prod-logs: ## Follow production-like logs
	docker compose -f docker-compose.prod.yml logs -f

backup: ## Dump production database and media into ./backups
	./scripts/backup.sh
