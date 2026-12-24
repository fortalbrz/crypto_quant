# crypto-quant: common tasks. `make help` lists them. Requires uv (https://docs.astral.sh/uv/).
.DEFAULT_GOAL := help
UV ?= uv
RUN := $(UV) run

.PHONY: help sync fmt lint typecheck test check ci cov live gpu gpu-remote docs build dist-check clean publish

help: ## Show this help
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

sync: ## Install dependencies (core + dev + all extras)
	$(UV) sync --all-extras

# ---- quality gate (CI failure fix order: fmt -> lint -> typecheck -> test) ----
fmt: ## Format code
	$(RUN) ruff format .

lint: ## Lint and auto-fix
	$(RUN) ruff check . --fix

typecheck: ## Static type check (pyrefly)
	$(RUN) pyrefly check

test: ## Offline tests (stop on first failure, 90 % coverage gate)
	$(RUN) pytest -x

check ci: fmt lint typecheck test ## Full CI order

cov: ## Offline tests with an HTML coverage report
	$(RUN) pytest --cov-report=html

live: ## Live tests (real services; opt-in)
	$(RUN) pytest -m live --no-cov -s

gpu: ## GPU tests on this machine (needs an NVIDIA GPU; opt-in)
	$(RUN) pytest -m gpu --no-cov

gpu-remote: ## GPU tests of the built wheel on a remote server (tools/gpu_remote.py)
	$(RUN) python tools/gpu_remote.py

docs: ## Write the configuration reference (docs/configuration.md)
	$(RUN) python -m crypto_quant.config.reference docs/configuration.md

# ---- packaging ----
build: ## Build sdist and wheel
	$(UV) build

dist-check: ## Build, check the metadata (twine) and run the wheel in a new empty folder outside the checkout
	rm -rf dist .dist-check
	$(UV) build
	uvx twine check dist/*
	$(UV) venv -q .dist-check
	$(UV) pip install -q --python .dist-check "$$(ls dist/*.whl)"
	set -e; unset CRYPTO_QUANT_CONFIG CRYPTO_QUANT_LIVE_ACCOUNT; \
	tmp="$$(mktemp -d)"; trap 'cd "$(CURDIR)" && rm -rf "$$tmp"' EXIT; cd "$$tmp"; \
	run() { $(UV) run -q --no-project --python "$(CURDIR)/.dist-check" crypto-quant "$$@"; }; \
	run --version; run init --defaults; run doctor --check; \
	$(UV) run -q --no-project --python "$(CURDIR)/.dist-check" python -c \
	"from crypto_quant.instruments import load_asset_map; load_asset_map()"

clean: ## Remove caches and build output
	rm -rf build dist .dist-check .pytest_cache .ruff_cache htmlcov .coverage *.egg-info src/*.egg-info
	find . -name __pycache__ -type d -not -path "./.venv/*" -prune -exec rm -rf {} +

publish: build ## Publish to PyPI using the UV_PUBLISH_TOKEN environment variable
	$(UV) publish
