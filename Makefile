VENV ?= .venv
PYTHON ?= python3
PY = $(VENV)/bin/python
.PHONY: install demo test eval check run
install:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install -r requirements-dev.txt
demo:
	$(PY) -m engine.demo
eval:
	$(PY) -m engine.evaluation
test:
	PDIE_PROVIDER=mock $(PY) -m pytest
check:
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .
	$(PY) -m compileall -q engine scripts tests
	PDIE_PROVIDER=mock $(PY) -m pytest
run:
	$(PY) -m uvicorn engine.api:app --host 127.0.0.1 --port 8000
