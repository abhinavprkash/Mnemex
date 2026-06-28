.PHONY: install dev infra-up infra-down test lint format migrate

install:
	python -m pip install -e ".[dev]"

dev:
	uvicorn hydradb.main:app --reload --host 0.0.0.0 --port 8000

infra-up:
	docker compose up -d postgres qdrant

infra-down:
	docker compose down

test:
	pytest

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

migrate:
	python -m alembic upgrade head
