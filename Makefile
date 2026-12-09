all: check

run-proxy:
	@python3 proxy.py

run-backend:
	@python3 backend.py

run-client:
	@python3 client.py

# Development only: mypy and ruff analyzers
#check:
#	@uv run mypy .
#	@uv run ruff check --fix .
#	@uv run ruff format .
#
