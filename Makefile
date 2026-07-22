.PHONY: install run test lint typecheck check

install:
	python3.11 -m venv .venv
	.venv/bin/python -m pip install --upgrade pip
	.venv/bin/python -m pip install -e ".[dev]"

run:
	.venv/bin/uvicorn app.main:app --reload

test:
	.venv/bin/python -m pytest

lint:
	.venv/bin/ruff check .

typecheck:
	.venv/bin/mypy app tests

check: lint typecheck test

