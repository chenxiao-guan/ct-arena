PYTHON ?= python3
UV ?= uv

.PHONY: install install-engine build-web dev-web lint format test run fixtures

# Install the arena. Install ct-engine first (see README); it is not on PyPI yet.
install:
	$(PYTHON) -m pip install -e ".[dev]"

# Helper for local checkouts: build/install the engine wheel from a sibling repo.
install-engine:
	$(PYTHON) -m pip install --index-url https://pypi.org/simple "ct-engine==0.2.1"

build-web:
	cd web && npm run build

dev-web:
	cd web && npm run dev:web

lint:
	ruff check .

format:
	ruff check --fix . && ruff format .

test:
	pytest -q

run:
	$(PYTHON) -m ct_arena --host 127.0.0.1 --port 8000

fixtures:
	$(PYTHON) scripts/gen_contract_fixtures.py
