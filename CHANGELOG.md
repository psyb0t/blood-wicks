# Changelog

## v0.2.0 (2027-01-02)

### Added

- `HEALTHCHECK_REQUIRE_TCP`, a comma-separated list of `ipv4:port` addresses for `wicks healthcheck`. When it is set, the healthcheck also fails unless at least one of those addresses accepts a TCP connection, tried in order with one second each. A container that shares another container's network can list ports the other container listens on, so its healthcheck fails once the two no longer share a network, for example after the other container is recreated. The server ignores the setting, and the healthcheck behaves as before when it is unset.

### Fixed

- The README gives the current number of REST and MCP parity cases, 192.

## v0.1.1 (2027-01-01)

The first published release. The v0.1.0 tag exists, but its release pipeline stopped at the output parity check, so no image, package or registry entry was published for it. v0.1.1 has the same server, library and outputs as v0.1.0.

### Fixed

- The output parity check compares values below 1e-6 within an absolute 1e-15 instead of 1e-18. The old limit failed `squeeze` values that differ from wickworks only by rounding noise around zero, such as -2.6e-16 against 2.2e-16. Every other value is still compared with a relative tolerance of 1e-9.
- The repository ships `AGENTS.md`, the contributor guide that `CLAUDE.md` links to.

## v0.1.0 (2027-01-01)

First release. A port of wickworks v0.9.0 to Blood.

### Added

- The 67 wickworks indicator types: 50 series indicators, the Smart Money Concepts outputs and the last-bar summaries, with the same parameters, defaults and error messages.
- HTTP API (`POST /`, `GET /health`, `GET /metadata`) and a stateless MCP server at `/mcp` with the `health`, `list_indicators`, `metadata` and `compute` tools.
- `wicks compute` for one computation from a JSON request or a CSV of bars, and `wicks healthcheck`.
- The `wicks` Blood library package.
- Distroless Docker image `psyb0t/blood-wicks`, running as an unprivileged user.
- Parity checks against wickworks for outputs, refused requests and the server.
- The server and the MCP transport run on blood-aichteeteapee, the Blood HTTP server library. A failed computation's reason is written to the request log line as `error`; the response still says only `indicator computation failed`.
- Documentation site, agent skill and MCP Registry entry.
- The `@psyb0t/blood-wicks` OpenClaw plugin, a bridge for agents that only start local stdio MCP servers, published to ClawHub. Claude Code and Codex plugin manifests install the skill.

### Differences from wickworks

- Request bodies are limited to `MAX_BARS × 512 + 1048576` bytes.
- `/health` and `/openapi.json` report blood-wicks' version.
- The `GET /mcp` event stream sends no keep-alive comments.
- A bar `time` from 2^63 to 2^64 - 1 gets 500, where wickworks wraps it to a negative time and answers.
- An unpaired UTF-16 surrogate escape in a string the answer never writes back gets 500, where wickworks reads it.
- The request log's `duration_ms` is the time of the server loop turn that answered the request.
