help:
	@echo "Available commands:"
	@echo "  build           - Build the Docker image"
	@echo "  install         - Install dependencies (uv sync --all-groups + npm)"
	@echo "  pyright         - Run Pyright"
	@echo "  format          - Apply ruff import sort and format to the whole tree"
	@echo "  audit           - Run ruff, ruff format --check, pyright, npm lint, and tests"
	@echo "  start           - Start the application"
	@echo "  stop            - Stop all containers"
	@echo "  restart         - Restart all containers"
	@echo "  logs            - Show logs from all containers"
	@echo "  logs-webapp     - Show logs from the webapp container"
	@echo "  shell           - Open a shell in the webapp container"
	@echo "  makemigrations  - Prepare database migrations"
	@echo "  migrate         - Run database migrations"
	@echo "  collectstatic   - Collect static files"
	@echo "  celery-beat     - View Celery beat scheduler logs"
	@echo "  celery-worker   - View Celery worker logs"
	@echo "  test            - Run all tests (pytest)"
	@echo "  clean           - Destroy Docker volumes (asks confirmation; exports+gzips DB first)"
	@echo "  reset           - clean then start (same DB warning; remind to re-import)"
	@echo "  db-export       - Export database to SQL file"
	@echo "  db-import       - Import database from SQL file (requires SQL_FILE=path)"
	@echo "  trigger-task    - Manually trigger a scheduled Celery task (requires TASK=name)"
	@echo "  test-coverage   - Run tests with coverage report (HTML + terminal)"
	@echo "  test-app        - Run tests for a specific app (requires APP=name, uses pytest)"

DOCKER_COMPOSE = docker compose --env-file .env -f scripts/docker/docker-compose.yml

# Install dependencies (runtime + dev groups for audit tools)
install:
	$(DOCKER_COMPOSE) exec webapp uv sync --frozen --all-groups
	$(DOCKER_COMPOSE) exec webapp npm install

# Pyright — '-v /opt' uses image '/opt/.venv' -> '/opt/venv', not host '/app/.venv'
pyright:
	$(DOCKER_COMPOSE) exec webapp pyright -v /opt

# Apply ruff import sort (I) and format to the whole tree
format:
	$(DOCKER_COMPOSE) exec webapp ruff check --select I --fix .
	$(DOCKER_COMPOSE) exec webapp ruff format .

# Full static + test audit (runs every check; fails at the end if any failed)
audit:
	@failed=0; \
	echo "==> ruff check"; $(DOCKER_COMPOSE) exec webapp ruff check . || failed=1; \
	echo "==> ruff format --check"; $(DOCKER_COMPOSE) exec webapp ruff format --check . || failed=1; \
	echo "==> pyright"; $(MAKE) pyright || failed=1; \
	echo "==> npm lint"; npm run lint:all || failed=1; \
	echo "==> test"; $(MAKE) test || failed=1; \
	if [ $$failed -ne 0 ]; then echo "audit FAILED"; exit 1; fi; \
	echo "audit OK"

# Build the Docker image
build:
	$(DOCKER_COMPOSE) build

# Start application
start:
	$(DOCKER_COMPOSE) up --build

# Stop all containers
stop:
	$(DOCKER_COMPOSE) down

# Restart all containers
restart:
	$(DOCKER_COMPOSE) restart

# Show logs from all containers
logs:
	$(DOCKER_COMPOSE) logs -f

# Show logs from web container
logs-webapp:
	$(DOCKER_COMPOSE) logs -f webapp


# Open a shell in the web container
shell:
	$(DOCKER_COMPOSE) exec webapp bash

# Prepare database migrations
makemigrations:
	$(DOCKER_COMPOSE) exec webapp python manage.py makemigrations

# Run database migrations
migrate:
	$(DOCKER_COMPOSE) exec webapp python manage.py migrate

# Collect static files
collectstatic:
	$(DOCKER_COMPOSE) exec webapp python manage.py collectstatic --noinput

# Run tests
test:
	$(DOCKER_COMPOSE) exec webapp python -m pytest -vv

# Run tests with coverage report
test-coverage:
	$(DOCKER_COMPOSE) exec webapp python -m pytest --cov --cov-report=term --cov-report=html

# Run tests for a specific app
test-app:
	$(if $(APP),,$(error APP is required. Example: make test-app APP=market_overview))
	$(DOCKER_COMPOSE) exec webapp python -m pytest $(APP)/tests

# Clean up Docker resources (destroys the Postgres data volume)
clean:
	@echo ""
	@echo "============================================================"
	@echo "WARNING: This will DESTROY the Postgres database volume."
	@echo "         All ingested data will be lost unless you re-import."
	@echo "============================================================"
	@echo ""
	@printf "Type 'yes' to export a compressed backup and continue: "; \
	read confirm; \
	if [ "$$confirm" != "yes" ]; then \
		echo "Aborted. Database was NOT destroyed."; \
		exit 1; \
	fi; \
	backup_sql="db_backup_$$(date +%Y%m%d_%H%M%S).sql"; \
	backup_gz="$${backup_sql}.gz"; \
	echo ""; \
	echo "Exporting database to $${backup_sql} ..."; \
	$(DOCKER_COMPOSE) exec -T webapp python manage.py db_export --output "/app/$${backup_sql}" || { \
		echo "ERROR: Export failed (are containers running?). Aborting — database NOT destroyed."; \
		exit 1; \
	}; \
	echo "Compressing to $${backup_gz} ..."; \
	gzip -f "$${backup_sql}"; \
	echo "$${backup_gz}" > .last_db_backup; \
	echo ""; \
	echo "============================================================"; \
	echo "Backup saved at: $${backup_gz}"; \
	echo "After the stack is back up, re-import with:"; \
	echo "  make db-import SQL_FILE=$${backup_gz}"; \
	echo "============================================================"; \
	echo ""; \
	$(DOCKER_COMPOSE) down -v; \
	docker system prune -f; \
	echo "Docker resources cleaned. Re-import the backup when ready."

# Clean and restart (export+confirm happen in clean; do not stop first or export fails)
reset: clean
	@echo ""
	@echo "Starting application at http://localhost:8000"
	@if [ -f .last_db_backup ]; then \
		echo "In another terminal, re-import the database with:"; \
		echo "  make db-import SQL_FILE=$$(cat .last_db_backup)"; \
	fi
	@echo ""
	$(DOCKER_COMPOSE) up --build

# Starts a Celery beat scheduler process inside container and schedules periodic tasks
celery-beat:
	$(DOCKER_COMPOSE) logs -f celery-beat

# Starts a Celery worker process inside container and processes tasks from the Redis queue
celery-worker:
	$(DOCKER_COMPOSE) logs -f celery-worker

# Export database
db-export:
	$(DOCKER_COMPOSE) exec webapp python manage.py db_export

# Import database
db-import:
	$(if $(SQL_FILE),,$(error SQL_FILE is required. Example: make db-import SQL_FILE=db_backup.sql))
	$(DOCKER_COMPOSE) exec webapp python manage.py db_import $(SQL_FILE) --no-confirm

# Trigger a scheduled Celery task
trigger-task:
	$(if $(TASK),,$(error TASK is required. Example: make trigger-task TASK=scheduled_market_prices_ingestion))
	@$(DOCKER_COMPOSE) exec webapp python manage.py trigger_task $(TASK) $(if $(ASYNC),--async,) || $(RUN_TMP) python manage.py trigger_task $(TASK) $(if $(ASYNC),--async,)

.PHONY: help install pyright format audit build start stop restart logs logs-webapp shell makemigrations migrate collectstatic test test-coverage test-app clean reset celery-beat celery-worker db-export db-import trigger-task
