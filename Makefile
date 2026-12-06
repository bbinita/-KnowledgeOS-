SHELL := /bin/bash
.DEFAULT_GOAL := help

.PHONY: help up down logs backend frontend migrate makemigrations test lint format build smoke superuser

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
