---
title: "Architecture"
description: "How a blood-wicks request flows from the HTTP server, MCP endpoint or command line through parsing, checks, indicator math and the shared SMC pass to JSON."
---

# Architecture

The repository is a Blood workspace with two packages. `wicks` is the computation library. `wicks_cli` builds the `wicks` binary, which wraps the library in an HTTP and MCP server, a command-line tool and a healthcheck.

```text
┌──────────────┐    ┌───────────────────────┐    ┌──────────────────────┐
│  HTTP, MCP,  │───▶│  parse and validate   │───▶│  checks: types,      │
│  CLI, caller │    │  the request          │    │  params, min bars    │
└──────────────┘    └───────────────────────┘    └──────────┬───────────┘
                                                            │
                                                            ▼
┌──────────────┐    ┌───────────────────────┐    ┌──────────────────────┐
│  camelCase   │◀───│  indicator functions  │◀───│  shared SMC analysis │
│  JSON        │    │  in request order     │    │  (on first use)      │
└──────────────┘    └───────────────────────┘    └──────────────────────┘
```

## Request path

1. **Entry.** [`cli/serve_http.blood`](https://github.com/psyb0t/blood-wicks/blob/main/cli/serve_http.blood) serves `POST /`, [`cli/serve_tools.blood`](https://github.com/psyb0t/blood-wicks/blob/main/cli/serve_tools.blood) the MCP `compute` tool, and [`cli/main.blood`](https://github.com/psyb0t/blood-wicks/blob/main/cli/main.blood) the command line. The event loop, request logs, body limit, shutdown and the MCP transport's checks come from [blood-aichteeteapee](https://github.com/psyb0t/blood-aichteeteapee), a Blood HTTP server library; blood-wicks supplies the routes, the response bodies and the tools.
2. **Parse.** [`wicks/src/request.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/request.blood) reads the body into bars and specs and applies the schema rules; [`csv_bars.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/csv_bars.blood) reads CSV. The server then checks the bar count and empty `bars` or `indicators`.
3. **Check.** `wicks.compute` in [`compute.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/compute.blood) rejects unknown types, checks parameters ([`validation.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/validation.blood)) and works out each one's minimum bars ([`requirements.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/requirements.blood)). It collects every shortfall before failing, so one error lists them all. Nothing is computed until every entry passes.
4. **Compute.** [`registry.blood`](https://github.com/psyb0t/blood-wicks/blob/main/wicks/src/registry.blood) dispatches each type to its function. Series indicators read the bar columns; SMC objects and summaries read from the shared analysis pass.
5. **Write.** The JSON is written directly, with camelCase keys, floats in their shortest round-trip form and `NaN` or infinity as `null`.

## The shared analysis pass

Order blocks, fair value gaps, BOS/CHoCH, swing levels, S/R levels, the recent range and the six summaries come from one analysis of the full history. It runs the first time an output needs it and is kept for the rest of the request.

`liquidity`, `retracements`, `previousHighLow` and `sessions` take parameters and are computed separately.

## Concurrency

The server opens one listener per worker on the same port. Each worker is a thread that accepts, computes and answers its own connections, so a slow request holds up only the connections of its worker.

## Determinism

The same bars and indicators always produce the same response. The computation reads no clock, randomness or state, and the library declares no capabilities. That is why replicas can sit behind any load balancer without affinity.

## Matching wickworks

The math reproduces the operation order of the Python libraries wickworks uses, including NumPy's pairwise summation and pandas' compensated rolling sums, because tiny rounding differences change which values come out near zero. The [parity checks](./compatibility.md#parity-checks) compare the two on every change.
