all: check

run-proxy:
	@uv run fastapi dev --entrypoint src.proxy:app

run-backend:
	@uv run fastapi dev --entrypoint src.backend:app

run-client:
	@uv run fastapi dev --entrypoint src.client:app

check:
	@uv run mypy src
	@uv run ruff check --fix src
	@uv run ruff format src
