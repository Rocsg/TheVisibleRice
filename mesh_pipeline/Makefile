.PHONY: install install-dev install-full clean format lint test export qc help

PYTHON := python3
VENV := .venv
PIP := $(VENV)/bin/pip
PYTHON_VENV := $(VENV)/bin/python

# Default dataset (override with DATASET=...)
DATASET ?= sample

# Directories
CONFIG_DIR := configs
OUTPUT_DIR := ../data/meshes

help:
	@echo "Visible Rice - Mesh Pipeline"
	@echo ""
	@echo "Installation:"
	@echo "  make install       Install base dependencies"
	@echo "  make install-dev   Install with dev tools (black, ruff, pytest)"
	@echo "  make install-full  Install all optional dependencies"
	@echo ""
	@echo "Development:"
	@echo "  make format        Format code (black + isort)"
	@echo "  make lint          Lint code (ruff)"
	@echo "  make test          Run tests"
	@echo "  make clean         Remove build artifacts and cache"
	@echo ""
	@echo "Pipeline:"
	@echo "  make export DATASET=name   Export meshes for dataset"
	@echo "  make qc DATASET=name       Run quality control on meshes"
	@echo "  make preview DATASET=name  Preview without export"
	@echo ""
	@echo "Examples:"
	@echo "  make install-dev"
	@echo "  make export DATASET=rice_sample"
	@echo "  make qc DATASET=rice_sample"

# ============================================================================
# Installation
# ============================================================================

$(VENV)/bin/activate:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip

install: $(VENV)/bin/activate
	$(PIP) install -e .
	@echo ""
	@echo "Installation complete. Activate with:"
	@echo "  source $(VENV)/bin/activate"

install-dev: $(VENV)/bin/activate
	$(PIP) install -e ".[dev]"
	@echo ""
	@echo "Dev installation complete. Activate with:"
	@echo "  source $(VENV)/bin/activate"

install-full: $(VENV)/bin/activate
	$(PIP) install -e ".[dev,viz,full]"
	@echo ""
	@echo "Full installation complete. Activate with:"
	@echo "  source $(VENV)/bin/activate"

freeze:
	$(PIP) freeze > requirements-lock.txt
	@echo "Dependencies frozen to requirements-lock.txt"

# ============================================================================
# Development
# ============================================================================

format:
	$(VENV)/bin/black src/ tests/
	$(VENV)/bin/isort src/ tests/

lint:
	$(VENV)/bin/ruff check src/ tests/

lint-fix:
	$(VENV)/bin/ruff check --fix src/ tests/

test:
	$(VENV)/bin/pytest tests/ -v

test-cov:
	$(VENV)/bin/pytest tests/ -v --cov=mesh_pipeline --cov-report=html

clean:
	rm -rf build/ dist/ *.egg-info/
	rm -rf .pytest_cache/ .ruff_cache/ .mypy_cache/
	rm -rf htmlcov/ .coverage
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true

clean-all: clean
	rm -rf $(VENV)

# ============================================================================
# Pipeline
# ============================================================================

export:
	@if [ ! -f "$(CONFIG_DIR)/$(DATASET).yaml" ]; then \
		echo "Error: Config file not found: $(CONFIG_DIR)/$(DATASET).yaml"; \
		exit 1; \
	fi
	$(PYTHON_VENV) -m mesh_pipeline.export_meshes \
		--config $(CONFIG_DIR)/$(DATASET).yaml \
		--output $(OUTPUT_DIR)/$(DATASET)/

preview:
	@if [ ! -f "$(CONFIG_DIR)/$(DATASET).yaml" ]; then \
		echo "Error: Config file not found: $(CONFIG_DIR)/$(DATASET).yaml"; \
		exit 1; \
	fi
	$(PYTHON_VENV) -m mesh_pipeline.export_meshes \
		--config $(CONFIG_DIR)/$(DATASET).yaml \
		--output $(OUTPUT_DIR)/$(DATASET)/ \
		--preview

qc:
	@if [ ! -d "$(OUTPUT_DIR)/$(DATASET)" ]; then \
		echo "Error: Mesh directory not found: $(OUTPUT_DIR)/$(DATASET)"; \
		exit 1; \
	fi
	$(PYTHON_VENV) -m mesh_pipeline.qc_mesh \
		--input $(OUTPUT_DIR)/$(DATASET)/ \
		--report $(OUTPUT_DIR)/$(DATASET)/qc_report.csv

batch-export:
	@for config in $(CONFIG_DIR)/*.yaml; do \
		dataset=$$(basename $$config .yaml); \
		echo "Processing: $$dataset"; \
		$(MAKE) export DATASET=$$dataset; \
	done

batch-qc:
	@for dir in $(OUTPUT_DIR)/*/; do \
		dataset=$$(basename $$dir); \
		echo "QC: $$dataset"; \
		$(MAKE) qc DATASET=$$dataset; \
	done
