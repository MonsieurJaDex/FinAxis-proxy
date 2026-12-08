all: check

run-proxy:
	@uv run src/proxy.py

run-backend:
	@uv run src/backend.py

run-client:
	@uv run fastapi dev --entrypoint src.client:app

check:
	@uv run mypy src
	@uv run ruff check --fix src
	@uv run ruff format src

test:
	@uv run pytest
