PYTHON ?= .venv/bin/python
NODE ?= node

.PHONY: check lint types test docs-links

check: lint types test docs-links

lint:
	$(PYTHON) -m ruff check pipeline scripts tests
	$(NODE) --check site/app.js
	$(NODE) --check site/year.js
	bash -n pipeline/install_schedule.sh
	bash -n scripts/doc-staleness.sh

types:
	$(PYTHON) -m mypy pipeline scripts tests

test:
	$(PYTHON) -m unittest discover -s tests -v

docs-links:
	$(PYTHON) scripts/check-doc-links.py
