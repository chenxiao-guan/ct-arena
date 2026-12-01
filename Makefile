PYTHON ?= python3
UV ?= uv

.PHONY: install install-engine lint format test run fixtures

# Install the arena. Install ct-engine first (see README); it is not on PyPI yet.
install:
	$(PYTHON) -m pip install -e ".[dev]"

# Helper for local checkouts: build/install the engine wheel from a sibling repo.
install-engine:
	$(PYTHON) -m pip install /path/to/ct-engine/dist/ct_engine-0.1.0-*.whl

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
