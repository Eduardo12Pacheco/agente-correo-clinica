.PHONY: install lock lint types imports test cov ui e2e eval build

install:
	uv sync --extra openai

lock:
	uv lock

lint:
	uv run ruff check .
	uv run ruff format --check .

types:
	uv run mypy --strict src

imports:
	uv run lint-imports

test:
	uv run pytest -q

cov:
	uv run pytest -m "not e2e and not docker" -q --cov=clinic_email_agent --cov-report=term-missing --cov-fail-under=85

ui:
	pnpm -C ui install --frozen-lockfile
	pnpm -C ui build

e2e:
	uv run pytest -m e2e -q

eval:
	uv run clinic-mail eval

build:
	uv build
