---
title: "Development"
description: "Build, lint, test and release blood-wicks with Docker and Make, including the parity checks against wickworks, the documentation site and dependencies."
---

# Development

Docker and Make are all you need. Every target runs in a development image that holds the pinned Blood toolchain, Python and wickworks.

```bash
git clone https://github.com/psyb0t/blood-wicks.git
cd blood-wicks
make help
```

## Targets

| Target | What it does |
| --- | --- |
| `make build` | Compile the `wicks` binary to `.build/wicks` |
| `make run`, `make stop`, `make status` | Run the production image on `127.0.0.1:8000`, stop it, show its health |
| `make lint` | `blood check` and `blood lint`, shellcheck, shfmt, actionlint, ruff and mypy |
| `make test` | Blood unit tests and the three parity checks |
| `make test-unit` | Blood unit tests only |
| `make test-parity`, `make test-errors`, `make test-server` | One parity check each; `make test-parity GROUP=name` runs one group of cases |
| `make bench` | Time the command-line tool against wickworks |
| `make sec` | Secret scan |
| `make build-image` | Build the production image as `psyb0t/blood-wicks:dev` |
| `make docs-build` | Build the documentation site |
| `make version` | Print the version; `make version V=X.Y.Z` changes it |
| `make fixtures-fetch` | Refresh the bar fixtures from the market-data service in `MARKET_DATA_URL` |

## Layout

| Path | What it holds |
| --- | --- |
| `wicks/` | The library package |
| `cli/` | The `wicks` binary: command line, server, healthcheck |
| `tests/` | Parity checks, benchmarks and fixture tools, in Python |
| `fixtures/` | Bar files and the parity and error cases |
| `docs/` | These pages |
| `website/` | The Docusaurus site that builds them |
| `scripts/` | Version, secret scan and documentation build |

## Unit tests

Blood tests live next to the code they test (`*_tests.blood` and `test` blocks). `make test-unit` runs them with the native engine.

## Parity checks

The parity checks install wickworks v0.9.0 from its repository into the development image and compare it with `.build/wicks` on the files in `fixtures/`. See [compatibility with wickworks](./compatibility.md#parity-checks). Add a case to `fixtures/cases/` for a new output, and to `fixtures/error_cases/` for a new refusal.

The bar files are committed, so tests need no network and no market-data service.

## Generated files

`wicks/src/metadata_catalog.blood` holds the `GET /metadata` catalog taken from wickworks and the version of `wicks/package.blood`. `make generate` regenerates it, and `make version V=X.Y.Z` runs that for you. `wicks/src/validation_unicode.blood` is generated from Python's `unicodedata`. Do not edit either by hand.

## Dependencies

Blood packages are pinned in `package.lock` (`make blood-lock` regenerates it). Python test dependencies are pinned in `pyproject.toml` and `uv.lock`, with an `exclude-newer` date so newer releases cannot enter the lock (`make pkg-lock`).

## Releases

The version lives in `wicks/package.blood`. `make version V=X.Y.Z` also writes it to `.agents/.codex-plugin/plugin.json`; `make lint` fails when the two differ. After changing it, regenerate the metadata catalog, so `/health` reports the new version.

A push to `main` runs lint, tests and the secret scan, then builds and publishes `latest` and `sha-<commit>`. A `vX.Y.Z` tag checks that it matches the package version, waits for that commit's `main` run, promotes the same image to the release tag, creates the GitHub release, and publishes the skill and the bridge plugin to ClawHub and the server to the MCP Registry.
