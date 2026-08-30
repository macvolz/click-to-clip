PY   := apps/api/.venv/bin/python
PIP  := apps/api/.venv/bin/pip
UVICORN := apps/api/.venv/bin/uvicorn

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

.PHONY: setup
setup: ## Create venvs and install all dependencies
	python3 -m venv apps/api/.venv
	$(PIP) install -r apps/api/requirements.txt pytest ruff
	cd apps/web && npm install

.PHONY: models
models: ## Fetch the local speech model (~40 MB, one time)
	bash scripts/fetch-models.sh

.PHONY: test
test: ## Run the full API test suite (unit + API + pipeline)
	cd apps/api && $(PY) -m pytest tests/ -q

.PHONY: lint
lint: ## Lint API (ruff) and web (eslint)
	cd apps/api && $(PY) -m ruff check app/ tests/
	cd apps/web && npx next lint

.PHONY: typecheck
typecheck: ## Type-check the web app (tsc --noEmit)
	cd apps/web && npx tsc --noEmit

.PHONY: build
build: ## Production build of the web app
	cd apps/web && npx next build

.PHONY: api
api: ## Run the API dev server on :8000
	cd apps/api && $(PY) -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

.PHONY: web
web: ## Run the web dev server on :3000
	cd apps/web && npx next dev -H 0.0.0.0 -p 3000

.PHONY: run
run: ## Run API + web together (Ctrl-C stops both)
	@trap 'kill 0' INT TERM; \
	  (cd apps/api && exec $(PY) -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --log-level info) & \
	  (cd apps/web && exec npx next dev -H 0.0.0.0 -p 3000) & \
	  echo "  API  → http://localhost:8000  (health: /api/health)"; \
	  echo "  Web  → http://localhost:3000"; \
	  wait

.PHONY: docker
docker: ## Build and run the full stack with Docker Compose
	docker compose up --build

.PHONY: clean
clean: ## Remove caches and build artifacts
	rm -rf apps/api/.venv apps/web/node_modules apps/web/.next
	find . -type d -name __pycache__ -not -path "./.git/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -not -path "./.git/*" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -not -path "./.git/*" -exec rm -rf {} + 2>/dev/null || true
