---
title: "Configuration"
description: "The environment variables blood-wicks reads (HOST, PORT, LOG_LEVEL, MAX_BARS, MIN_BARS, WORKERS and HEALTHCHECK_REQUIRE_TCP), their defaults and what each one changes."
---

# Configuration

`wicks serve` reads its settings from environment variables when it starts. The defaults work for a first run. A change takes effect on the next start.

| Variable | Default | What it does |
| --- | --- | --- |
| `HOST` | `0.0.0.0` | Address to listen on. An IPv4 address or `localhost`; anything else stops the server with an error |
| `PORT` | `8000` | Port to listen on. `wicks healthcheck` reads it too |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` (or `WARN`), `ERROR` or `CRITICAL`, in any case. An unknown name means `INFO` |
| `MAX_BARS` | `5000` | The most bars one request may carry. A larger request gets HTTP 413 (over MCP, an error result). It also sets the request body limit |
| `MIN_BARS` | `50` | The minimum bars for every SMC output and every summary. Series indicators work out their own minimum from their parameters. The command-line tool reads it too |
| `WORKERS` | `2` | Threads that accept and compute requests. Values below 1 mean 1, and the count is capped at the number of available CPUs |
| `HEALTHCHECK_REQUIRE_TCP` | empty | Comma-separated `ipv4:port` addresses for `wicks healthcheck`. When set, at least one of them must accept a TCP connection too. See [the healthcheck](./cli.md#healthcheck). The server ignores it |

A value that is not a valid integer is ignored and the default applies, without a warning.

## Request body limit

The server rejects a body larger than `MAX_BARS × 512 + 1048576` bytes with HTTP 413, before parsing it. At the default `MAX_BARS` that is 3608576 bytes. The limit never exceeds 1 GiB.

## Logs

The server writes one JSON object per line to stderr: a `listening` line at startup with the version and settings, one `request` line per request with `method`, `path`, `status` and `duration_ms`, and a `stopped` line. Responses with a 5xx status are logged at `ERROR`, and a failed computation adds its reason as `error`, which the response body never carries. Request bodies and headers are never logged.

## Examples

```bash
docker run --rm \
  -p 127.0.0.1:8000:8000 \
  -e LOG_LEVEL=WARNING \
  -e MAX_BARS=20000 \
  psyb0t/blood-wicks:latest
```

Raising `MAX_BARS` raises the memory and CPU one request can use. The analysis behind the SMC outputs walks the whole history, so a request for `orderBlocks` on 20000 bars takes longer than one on 500.

Lowering `MIN_BARS` lets the SMC outputs run on shorter histories. Swing, order block and support/resistance detection need history to find anything, so a very low value mostly returns empty arrays. [`srLevels`](./smc.md#srlevels) returns nothing below 50 bars whatever this setting says.

## What is not configurable

- There is no authentication setting. Put access control in a reverse proxy; see [Security](./security.md).
- The timezone is UTC. Bars are unix seconds, and every time bucket (VWAP anchors, previous-period high and low, sessions) uses UTC.
