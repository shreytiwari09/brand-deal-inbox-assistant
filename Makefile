PYTHON ?= python3

.PHONY: demo live test

.venv/ready: pyproject.toml
	$(PYTHON) -m venv .venv
	.venv/bin/pip install --quiet --editable ".[dev]"
	touch .venv/ready

demo: .venv/ready
	.venv/bin/dealdesk demo

live: .venv/ready
	.venv/bin/dealdesk live

test: .venv/ready
	.venv/bin/pytest -q
