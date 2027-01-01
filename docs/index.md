---
title: "blood-wicks"
description: "blood-wicks computes technical indicators and market-structure objects from OHLCV bars, as an HTTP and MCP server, a command-line tool and a Blood library."
---

# blood-wicks

blood-wicks takes OHLCV bars (time, open, high, low, close, volume) and a list of the indicators you want, and returns exactly those indicators. It has 50 indicator series (RSI, MACD, Bollinger, ADX, Ichimoku and the rest), Smart Money Concepts objects (order blocks, fair value gaps, breaks of structure, swing and support/resistance levels) and last-bar summaries.

It is a port of [wickworks](https://github.com/psyb0t/docker-wickworks) to the [Blood](https://github.com/anomalyco/blood) programming language. The indicator names, parameters, response shapes, HTTP status codes and MCP tools are the same, and the output is checked against wickworks v0.9.0 on real market data. [Compatibility with wickworks](./compatibility.md) lists what differs.

It has no database, no market data of its own and no trading signals. You bring the bars, it returns numbers.

## Three ways to use it

| Use | When |
| --- | --- |
| [HTTP and MCP server](./deployment.md) | A service that other programs and agents call |
| [Command-line tool](./cli.md) | One computation from a file or a pipe, with no server running |
| [Blood library](./library.md) | A Blood program that computes indicators in its own process |

## Quick start

Compute RSI and MACD from a CSV file without starting a server:

```bash
docker run --rm -i psyb0t/blood-wicks compute - \
  --indicators '{"rsi":true,"macd":true}' < bars.csv
```

`bars.csv` has a header row and one bar per line, oldest first:

```text
time,open,high,low,close,volume
1700000000,1.0832,1.0851,1.0828,1.0844,1247
```

`time` is in unix seconds (UTC). One bar is not enough for any of these indicators; MACD at its defaults needs 35.

Or run the server:

```bash
docker run --rm -p 127.0.0.1:8000:8000 psyb0t/blood-wicks
```

```bash
curl -s http://localhost:8000/health
```

```json
{
  "ok": true,
  "version": "0.1.0"
}
```

## Pages

| Page | What it covers |
| --- | --- |
| [Install and run](./deployment.md) | Docker, Docker Compose, image tags, healthcheck, building from source |
| [Configuration](./configuration.md) | Every environment variable and its default |
| [Command line](./cli.md) | `wicks compute`, `wicks serve`, `wicks healthcheck`, input formats and exit codes |
| [Blood library](./library.md) | Calling the computation from Blood code |
| [REST API](./api.md) | Routes, request and response shapes, errors |
| [Indicator reference](./indicators.md) | Every series indicator with parameters, defaults and outputs |
| [SMC and summaries](./smc.md) | Order blocks, fair value gaps, structure, sessions and the summaries |
| [MCP server](./mcp.md) | The `/mcp` endpoint and its tools |
| [Agent integrations](./agent-integrations.md) | The agent skill and MCP client setup |
| [Security](./security.md) | No authentication, exposure and input limits |
| [Troubleshooting](./troubleshooting.md) | Error messages and their fixes |
| [Architecture](./architecture.md) | How a request is processed |
| [Compatibility with wickworks](./compatibility.md) | Differences, parity checks and speed |
| [Development](./development.md) | Building, testing and releasing |
