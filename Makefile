.PHONY: up down test lint format

up:
	docker compose up -d --build

down:
	docker compose down

test:
	uv run --directory services/inference pytest
	uv run --directory services/api pytest

lint:
	uv run --directory services/inference ruff check .
	uv run --directory services/inference ruff format --check .
	uv run --directory services/inference mypy
	uv run --directory services/api ruff check .
	uv run --directory services/api ruff format --check .
	uv run --directory services/api mypy

format:
	uv run --directory services/inference ruff check --fix .
	uv run --directory services/inference ruff format .
	uv run --directory services/api ruff check --fix .
	uv run --directory services/api ruff format .
