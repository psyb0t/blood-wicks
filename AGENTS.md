# blood-wicks

Instructions for coding agents and for people changing this repository. Users of blood-wicks want the documentation site, https://psyb0t.github.io/blood-wicks/, not this file.

## Agent setup

`CLAUDE.md` is a committed symlink to `AGENTS.md`, and `.claude` is a committed symlink to `.agents`. Edit `AGENTS.md` and the files under `.agents/` directly.

## What it is

A port of [wickworks](https://github.com/psyb0t/docker-wickworks) v0.9.0 to the Blood language: OHLCV bars and a map of requested indicators in, only those outputs back. 67 indicator types (series, Smart Money Concepts objects, last-bar summaries), served over REST (`POST /`), stateless MCP (`/mcp`), a CLI (`wicks compute`) and a Blood library package. No database, no authentication, no outbound calls, no state. Behaving like wickworks is the contract.

## Architecture

- `wicks/`: library package `wicks`, `caps: []`. `request.blood` and `csv_bars.blood` parse, with `pyjson.blood` reading JSON as Python's `json.loads` does and `schema.blood` validating and writing errors as Pydantic does; `validation*.blood` and `requirements.blood` check; `registry.blood` dispatches; `compute.blood` runs a request and writes JSON.
- `cli/`: package `wicks_cli`, binary `wicks`. `main.blood` (commands and `compute`), `serve*.blood` (environment settings, routes and response bodies, MCP tools, healthcheck). The server loop, request logs and the MCP transport are `aichteeteapee.serbewr` and `aichteeteapee.emseepee` from blood-aichteeteapee; blood-wicks implements their `Handler` and `Tools`.

Request path: HTTP, MCP or CLI -> parse into `Request` -> server checks (bar count, empty input) -> `wicks.compute` pre-flight (types, params, bar minimums, known wickworks crashes) -> indicator functions and the cached SMC analysis -> camelCase JSON.

Indicator code by area, all in namespace `wicks`: `averages*` (moving averages), `series*` (volatility, volume, bands, trailing stops), `momentum.blood`, `multi*` (multi-output indicators), `events*` (liquidity, sessions, retracements, previous high and low), `analysis*` (the shared SMC pass and summaries), `window.blood` (shared rolling and EMA routines).

## Stack

- Blood 0.0.28, pinned by version and checksum in `Dockerfile` and `Dockerfile.dev`. Packages `http`, `mcp`, `schedule` and `tls`, plus blood-aichteeteapee v0.1.0 and blood-ctxerrors v0.2.0 from Git tags, locked in `package.lock`.
- Image: distroless Debian, one binary, user 65532.
- Verification: Python with wickworks v0.9.0 as the reference, locked in `uv.lock`.
- Documentation: Docusaurus in `website/`, pages in `docs/`.
- CI: `.github/workflows/pipeline.yml` calling `psyb0t/reusable-github-workflows`.

## Layout

| Path | What it holds |
| --- | --- |
| `wicks/`, `cli/` | Blood packages (see Architecture) |
| `tests/` | Parity checks, benchmarks, fixture and metadata generators (Python) |
| `fixtures/bars/` | Committed bar files |
| `fixtures/cases/`, `fixtures/error_cases/` | Output and refusal cases |
| `docs/`, `website/`, `scripts/build-docs.py` | Documentation site |
| `.agents/skills/blood-wicks/` | The agent skill |
| `.agents/plugins/blood-wicks/` | The OpenClaw stdio-to-HTTP MCP bridge plugin (MIT) |
| `.agents/.claude-plugin/`, `.agents/.codex-plugin/` | Claude Code and Codex plugin manifests |
| `.agents/rules/` | Rules for changing this repository |
| `server.json`, `glama.json` | MCP Registry and Glama metadata |
| `THIRD_PARTY.md`, `LICENSES/` | Notices for ported and compiled-in code |

## Commands

Docker and Make are enough; every target runs in the dev image.

```bash
make help          # every target
make build         # .build/wicks
make lint          # blood check + lint, shell, workflow and Python checks
make test          # Blood unit tests + output, error and server parity
make run           # production image on 127.0.0.1:8000
make docs-build    # build the documentation site
make sec           # secret scan
make version       # print, or V=X.Y.Z to change
```

## Project-specific landmines

- The version `/health` and `/openapi.json` report is the `SRV_VERSION` constant in the generated `wicks/src/metadata_catalog.blood`. `make version V=X.Y.Z` edits `wicks/package.blood` and then runs `make generate` to refresh it; `make lint` fails when the two differ.
- `metadata_catalog.blood` and `validation_unicode.blood` are generated. Do not edit them.
- `wicks/src/crashes.blood` reproduces requests on which wickworks answers 500. They are deliberate.
- The float operation order in the indicator code reproduces NumPy and pandas. Reordering arithmetic that is algebraically equal breaks parity.
- The MCP `serverInfo` name `wickworks` and version (the MCP Python SDK's, `1.27.1`) are wickworks' own on purpose, so wickworks clients work unchanged.
- Error texts, JSON decode messages, nesting limits and the MCP tool descriptions follow Python 3.12, the version wickworks' image runs. The dev image's Python is pinned to 3.12 for that reason; the texts change between Python versions.
- `metadata_catalog.blood` also holds `/openapi.json`, `/docs`, `/redoc` and `/docs/oauth2-redirect`, fetched from wickworks by `make generate`.
- `.dockerignore` excludes everything and lists what the builds need. A new file a Dockerfile copies must be added there.
- `server.json` and the plugin's `package.json` and `openclaw.plugin.json` keep version `0.0.0`; the publish jobs stamp the tag. `.agents/.codex-plugin/plugin.json` carries the release version, which `make version` writes.
- `server.json`'s `name` equals the `Dockerfile` label.
- `scripts/build-docs.py` fails when `docs/*.md` and its `DOCS` list differ.

## Rules

Rules for every change live in `.agents/rules/`, one file per topic. Read the ones that match what you are touching before editing.
