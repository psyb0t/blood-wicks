---
title: "Compatibility with wickworks"
description: "How blood-wicks differs from wickworks, how the parity checks compare the two, and the measured speed of both."
---

# Compatibility with wickworks

blood-wicks is a port of [wickworks](https://github.com/psyb0t/docker-wickworks) v0.9.0. It takes the same requests and returns the same responses: the same 67 indicator types, parameters, defaults and error messages, the same 422 validation bodies down to the JSON decode messages, the same HTTP routes, status codes and documentation pages, and the same four MCP tools with the same error texts. It also keeps wickworks' behaviour where that is surprising, such as [`chandelierExit` ignoring `multiplier`](./indicators.md#chandelierexit).

## What differs

| Area | wickworks | blood-wicks |
| --- | --- | --- |
| Ways to run | HTTP and MCP server | Also a [command-line tool](./cli.md) and a [Blood library](./library.md) |
| Request body size | No limit | [`MAX_BARS × 512 + 1048576` bytes](./configuration.md#request-body-limit) |
| Version in `/health` and `/openapi.json` | wickworks' version | blood-wicks' version. MCP `serverInfo` reports the same name and version as wickworks |
| `GET /mcp` event stream | Sends a keep-alive comment every 15 seconds | Sends nothing and stays open |
| A bar `time` from 2^63 to 2^64 - 1 | pandas wraps it to a negative number and the request succeeds | 500 `Internal Server Error`, as for any time pandas cannot convert |
| A string with an unpaired UTF-16 surrogate escape, such as `"\ud800"`, that the answer never writes back | Read like any other string | 500 `Internal Server Error`; both answer 500 when the string is written back |
| Request log `duration_ms` | Time for that request | Time for the server loop turn that answered it |
| `WORKERS` | uvicorn processes | Threads in one process, at most one per CPU |
| `HOST` and `PORT` | Fixed in the image | Read from the environment |
| First SMC request | Slow while numba compiles | No warm-up |
| `DISABLE_SMC_FAST` | Turns off the numba code | Does not exist |
| Healthcheck | Asks `/health` only | [`wicks healthcheck`](./cli.md#healthcheck), which can also require other addresses to answer with `HEALTHCHECK_REQUIRE_TCP` |

## Parity checks

The repository runs wickworks v0.9.0 next to blood-wicks and compares them on seven sets of bars. Six are real market data (EURUSD, BTCUSD, US500, XAUUSD and BTCUSDT) and one is a copy of a EURUSD set with a flat stretch added, to exercise bars with no range.

| Check | What it compares | Result for 0.2.0 |
| --- | --- | --- |
| Outputs | Every indicator case on every bar set, with numbers within a relative tolerance of 1e-9, or within 1e-15 for values below 1e-6 | 2079 checks, 0 failed |
| Errors | Refused requests and the minimum bar counts | 546 cases and 144 bar requirements, 0 failed |
| Server | REST and MCP answers to the same requests, including 422 bodies, MCP error texts and the documentation pages | 192 cases, 0 failed |

`make test` runs all three; see [Development](./development.md).

## Speed

These are rough figures from one busy development machine, not a controlled benchmark. Run them on your own hardware before relying on them.

| Measurement | wickworks | blood-wicks |
| --- | --- | --- |
| Requests per second, 1 client | 13.5 | 220 |
| Requests per second, 4 clients | 24 | 406 |

Each request carried 5000 bars and asked for `rsi`, `macd` and `ema`, and both servers ran 2 workers.

One `wicks compute` run on 5000 bars with the same three indicators takes about 5 ms, from process start to the printed JSON.

`make bench` times the command-line tool against wickworks already warm in the same Python process.
