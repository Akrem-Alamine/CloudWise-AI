.PHONY: help install dev run test lint migrate docker-up docker-down clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install production dependencies
	pip install -e .

dev: ## Install development dependencies
	pip install -e ".[dev]"

run: ## Run the backend server
	uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000

test: ## Run test suite
	pytest tests/ -v --cov=backend --cov=agents --cov-report=term-missing

lint: ## Run linters
	ruff check .
	ruff format --check .
	mypy backend/ agents/

format: ## Format code
	ruff check --fix .
	ruff format .

migrate: ## Run database migrations
	alembic upgrade head

migrate-create: ## Create a new migration (usage: make migrate-create msg="description")
	alembic revision --autogenerate -m "$(msg)"

docker-up: ## Start all services with Docker
	docker compose up -d

docker-down: ## Stop all Docker services
	docker compose down

docker-build: ## Build Docker images
	docker compose build

clean: ## Clean up caches and build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .mypy_cache .ruff_cache htmlcov .coverage

keygen: ## Generate JWT RS256 key pair
	mkdir -p keys
	openssl genrsa -out keys/jwt_private.pem 2048
	openssl rsa -in keys/jwt_private.pem -pubout -out keys/jwt_public.pem
