.PHONY: install dev test lint build clean

# ── Desenvolvimento ───────────────────────────���────────────────────────────────

install:
	pip install -e ".[dev]"

dev:
	python main.py

test:
	pytest

lint:
	ruff check .
	ruff format --check .

format:
	ruff format .

# ── Build ─────────────────────────────────────────────────────────────────��────

build:
	pyinstaller engelinc.spec --distpath dist --workpath build_work --noconfirm

build-macos:
	bash scripts/build_macos.sh

build-windows:
	scripts/build_windows.bat

# ── Limpeza ────────────────────────────────────────────────────────────────────

clean:
	rm -rf build_work dist .pytest_cache
	find . -type d -name __pycache__ -not -path "./.venv/*" -exec rm -rf {} +
	find . -name "*.pyc" -not -path "./.venv/*" -delete
