# Developer shortcuts. Assumes an activated virtualenv and a PostGIS DATABASE_URL.
PYTHON ?= python
export DAMREADY_DEBUG ?= 1

.PHONY: help install lint format test coverage run demo pdfs screenshots docker check

help:
	@grep -E '^[a-z]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

install: ## Install development dependencies
	$(PYTHON) -m pip install -r requirements-dev.txt

lint: ## Ruff lint and format check
	ruff check .
	ruff format --check .

format: ## Format and auto-fix
	ruff format .
	ruff check --fix .

test: ## Run the test suite
	pytest

coverage: ## Tests with a coverage report
	pytest --cov --cov-report=term --cov-report=html

check: ## Django checks and migration check
	$(PYTHON) manage.py check
	$(PYTHON) manage.py makemigrations --check --dry-run

run: ## Development server
	$(PYTHON) manage.py runserver

demo: ## Load the fictional demo plan (login demo / damready-demo)
	$(PYTHON) manage.py migrate
	$(PYTHON) manage.py seed_demo

pdfs: ## Export the demo plan's PDFs and flowcharts to build/
	$(PYTHON) manage.py export_plan --demo --out build --prefix willow-creek-demo-

screenshots: ## Regenerate README images (needs the dev server and Playwright)
	node scripts/screenshots.cjs

docker: ## Build the container image with local build metadata
	docker build --build-arg DAMREADY_VERSION=$$($(PYTHON) -c "import damready; print(damready.__version__)") \
	  --build-arg DAMREADY_BUILD=local --build-arg DAMREADY_COMMIT=$$(git rev-parse HEAD) -t damready:local .
