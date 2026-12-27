PYTHON ?= ../venv/Scripts/python.exe

.PHONY: check test

check:
	$(PYTHON) -m pytest --cov=packages --cov-report=term-missing

test:
	$(PYTHON) -m pytest -q
