.PHONY: setup run test lint format

setup:
	uv sync
	uv run python manage.py migrate
	uv run python manage.py import_places
	uv run python manage.py import_stations

run:
	uv run python manage.py runserver

test:
	uv run pytest --cov --cov-fail-under=95

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy .

format:
	uv run ruff check --fix .
	uv run ruff format .
