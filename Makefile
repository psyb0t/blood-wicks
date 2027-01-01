SHELL := /bin/bash
.DEFAULT_GOAL := help

DEV_IMAGE := blood-wicks-dev
TOOLS_IMAGE := blood-wicks-tools
DOCS_IMAGE := blood-wicks-docs
IMAGE ?= psyb0t/blood-wicks:dev
CONTAINER := blood-wicks-local
UID := $(shell id -u)
GID := $(shell id -g)
DEV_ARGS := --rm --init --user $(UID):$(GID) --cap-drop ALL \
	--security-opt no-new-privileges -e HOME=/tmp -e UV_CACHE_DIR=/tmp/uv-cache \
	-v "$(CURDIR):/work" -w /work
DEV_RUN := docker run $(DEV_ARGS) --network none $(DEV_IMAGE)
DEV_BLOOD := $(DEV_RUN) bash -ec 'cp -R "$$BLOOD_PKG_CACHE" /tmp/blood-pkgs; \
	export BLOOD_PKG_CACHE=/tmp/blood-pkgs; exec blood --frozen "$$@"' blood

export V RELEASE_TAG MARKET_DATA_URL GROUP

.PHONY: help dev-tools dev-image shell dep pkg-lock blood-lock build format lint test test-unit \
	test-parity test-errors test-server bench bench-build bench-raw fixtures-fetch sec build-image run stop status \
	audit-compose docs-image docs-build docs-audit version check-release-tag generate clean

help: ## List supported operations
	@awk 'BEGIN {FS = ":.*## "}; /^[a-zA-Z0-9_.-]+:.*## / {printf "%-20s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

dev-tools: ## Build the pinned native toolchain
	docker build --target tools -f Dockerfile.dev -t $(TOOLS_IMAGE) .

dev-image: ## Build the toolchain and the wickworks verification environment
	docker build --target dev -f Dockerfile.dev -t $(DEV_IMAGE) . >&2

shell: dev-image ## Open a shell in the dev environment
	docker run -it $(DEV_ARGS) --network none $(DEV_IMAGE) bash

dep: dev-image ## Install the pinned development dependencies in the dev image

pkg-lock: dev-tools ## Regenerate the Python verification lockfile
	docker run $(DEV_ARGS) $(TOOLS_IMAGE) uv lock

blood-lock: dev-tools ## Regenerate the Blood dependency lockfile
	docker run $(DEV_ARGS) $(TOOLS_IMAGE) blood pkg lock

build: dev-image ## Build the wicks binary into .build/wicks
	mkdir -p .build
	$(DEV_BLOOD) build wicks_cli.main --release -o .build/wicks >&2

format: dev-image ## Format the Python verification code
	$(DEV_RUN) ruff check --select I --fix tests scripts
	$(DEV_RUN) ruff format tests scripts

lint: dev-image ## Check Blood, shell, workflows and Python
	$(DEV_BLOOD) check
	$(DEV_BLOOD) lint
	$(DEV_RUN) shellcheck scripts/version.sh
	$(DEV_RUN) shfmt -d scripts/version.sh
	$(DEV_RUN) actionlint .github/workflows/*.yml
	$(DEV_RUN) ruff check tests scripts
	$(DEV_RUN) ruff format --check tests scripts
	$(DEV_RUN) mypy tests scripts
	@test "$$(bash scripts/version.sh)" = "$$(sed -n 's/^pub const SRV_VERSION: str = "\(.*\)"$$/\1/p' wicks/src/metadata_catalog.blood)" \
		|| { echo "wicks/src/metadata_catalog.blood serves a stale version: run make generate" >&2; exit 1; }
	@test "$$(bash scripts/version.sh)" = "$$(sed -n 's/^  "version": "\(.*\)",$$/\1/p' .agents/.codex-plugin/plugin.json)" \
		|| { echo ".agents/.codex-plugin/plugin.json has a different version: run make version V=X.Y.Z" >&2; exit 1; }

generate: dev-image ## Regenerate wicks/src/metadata_catalog.blood from wickworks and the package version
	$(DEV_RUN) python -m tests.gen_metadata

test: test-unit test-parity test-errors test-server ## Run every test and parity check

test-unit: dev-image ## Run the Blood unit tests
	$(DEV_BLOOD) test --engine native

test-parity: build ## Compare indicator outputs with wickworks (GROUP=name for one group)
	$(DEV_RUN) bash -ec 'exec python -m tests.parity $${GROUP:+--group "$$GROUP"}'

test-errors: build ## Compare refusals and bar requirements with wickworks
	$(DEV_RUN) python -m tests.errors_parity

test-server: build ## Compare the REST and MCP server with wickworks
	$(DEV_RUN) python -m tests.server_parity

bench: build ## Time blood-wicks against wickworks on the real fixtures
	$(DEV_RUN) python -m tests.bench

bench-build: dev-image ## Build the in-process benchmark binary into .build/wicks-bench
	mkdir -p .build
	$(DEV_BLOOD) build wicks_bench.main --release -o .build/wicks-bench >&2

bench-raw: build bench-build ## Time blood-wicks in-process against raw pandas-ta, smartmoneyconcepts and pandas
	$(DEV_RUN) python -m tests.bench_raw

fixtures-fetch: dev-image ## Refresh fixtures/bars from a market-data service (MARKET_DATA_URL)
	docker run $(DEV_ARGS) -e MARKET_DATA_URL $(DEV_IMAGE) python -m tests.fetch_fixtures

sec: dev-image ## Scan the source tree for secrets
	$(DEV_RUN) python scripts/security.py

build-image: ## Build the production image as IMAGE (default psyb0t/blood-wicks:dev)
	docker build -t $(IMAGE) .

run: build-image ## Run the production image on 127.0.0.1:8000 with the runtime hardening
	docker run -d --name $(CONTAINER) --init --read-only --cap-drop ALL \
		--security-opt no-new-privileges --tmpfs /tmp:size=64m,noexec,nosuid \
		--memory 512m --cpus 1 --pids-limit 256 -p 127.0.0.1:8000:8000 $(IMAGE)

stop: ## Stop and remove the local container
	docker rm -f $(CONTAINER)

status: ## Show the local container and its health
	docker ps -a --filter name=^$(CONTAINER)$$ --format '{{.Names}} {{.Status}}'

audit-compose: ## Check docker-compose.yml against the container hardening policy
	~/.claude/scripts/audit-compose.sh --file docker-compose.yml

docs-image: ## Install frozen documentation dependencies
	docker build --target docs -f Dockerfile.dev -t $(DOCS_IMAGE) .

docs-build: docs-image ## Build the documentation site
	docker run $(DEV_ARGS) --network none $(DOCS_IMAGE) python3 scripts/build-docs.py

docs-audit: docs-image ## Audit the documentation dependency graph
	docker run $(DEV_ARGS) $(DOCS_IMAGE) bash -ec 'cd /opt/docs-deps; pnpm audit --audit-level high'

version: ## Read or update the canonical version with V=X.Y.Z, then regenerate the served version
	@bash scripts/version.sh
	@if [ -n "$(V)" ]; then $(MAKE) --no-print-directory generate; fi

check-release-tag: ## Check that the release tag matches the package manifest
	@bash scripts/version.sh --check-tag

clean: ## Remove build output, logs and scan reports
	find .build .logs -mindepth 1 -delete 2>/dev/null || true # intentional: the directories may not exist yet
	find . -maxdepth 1 -name sec.sarif -delete
