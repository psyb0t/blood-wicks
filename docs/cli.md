---
title: "Command line"
description: "The wicks command-line tool: compute indicators from a JSON request or a CSV of bars, run the server, check its health, input formats and exit codes."
---

# Command line

The `wicks` binary has four commands: `compute`, `serve`, `healthcheck` and `help`.

```text
wicks compute REQUEST.json
wicks compute BARS.csv --indicators JSON [--symbol NAME] [--timeframe LABEL]
wicks compute BARS.csv --indicators-file FILE [--symbol NAME] [--timeframe LABEL]
wicks serve
wicks healthcheck
```

Run it from the Docker image (see [Install and run](./deployment.md#command-line-in-the-image)) or from a binary you built yourself. Every example below uses `wicks`; with Docker, replace it with `docker run --rm -i psyb0t/blood-wicks`.

## compute

`compute` reads one file, computes, writes the response JSON to stdout and exits. No server is involved. The response is the same JSON that [`POST /`](./api.md#post-) returns for the same input.

The file comes right after `compute`. `-` reads it from stdin.

### From a JSON request

The file is a request body exactly as [`POST /`](./api.md#post-) takes it:

```json
{
  "symbol": "SYMBOL_X",
  "timeframe": "H1",
  "bars": [
    {
      "time": 1700000000,
      "open": 1.0832,
      "high": 1.0851,
      "low": 1.0828,
      "close": 1.0844,
      "volume": 1247
    }
  ],
  "indicators": {
    "vwap": true
  }
}
```

```bash
wicks compute request.json
```

`--indicators` or `--indicators-file` replaces the request's `indicators`. `--symbol` and `--timeframe` do nothing for a JSON request; set them in the file.

### From a CSV of bars

```bash
wicks compute bars.csv \
  --indicators '{"rsi":true,"ema50":{"type":"ema","length":50}}' \
  --symbol SYMBOL_X \
  --timeframe H1
```

```bash
wicks compute bars.csv --indicators-file indicators.json
```

```bash
cat bars.csv | wicks compute - --indicators '{"rsi":true}'
```

The CSV rules:

- The first line names the columns. `time`, `open`, `high`, `low` and `close` are required and `volume` is optional (0 when missing). Names are case insensitive, columns may come in any order, and other columns are ignored.
- `time` is whole unix seconds, strictly increasing from line to line.
- Each bar follows the same [rules as in JSON](./api.md#bars).
- Fields are split on commas, so quoted fields are not supported. Windows line endings and blank lines are fine.
- A byte order mark at the start of the file, which some spreadsheet exports add, is skipped.

`--indicators` takes the same object as the [`indicators` field](./api.md#the-indicators-object).

### Which format is read

Input whose first non-blank character is `{` is a JSON request. Anything else is CSV. `--csv`, or a file name ending in `.csv`, forces CSV.

### Limits

`compute` applies `MIN_BARS` and every indicator rule. It does not apply `MAX_BARS` or the server's body limit, and an empty `indicators` object returns just `symbol`, `timeframe` and `candles`.

## serve

```bash
wicks serve
```

Runs the HTTP and MCP server until `SIGINT` or `SIGTERM`. It takes no arguments; [configure it](./configuration.md) with environment variables.

## healthcheck

```bash
wicks healthcheck
```

Calls `GET /health` on `127.0.0.1` at `PORT`. It prints nothing and exits 0 when the server answers, or prints one line to stderr and exits 1. The Docker image uses it as its `HEALTHCHECK`.

When `HEALTHCHECK_REQUIRE_TCP` lists addresses, the server answering is not enough: at least one of them must also accept a TCP connection. It tries them in order, gives each one second, and stops at the first that answers. A malformed entry fails the check. This is for a container that shares another container's network (`network_mode: service:<name>` in Compose): list ports the other container listens on, and the check fails once the two no longer share a network, which happens when the other container is recreated and this one keeps running.

```bash
HEALTHCHECK_REQUIRE_TCP=10.0.0.1:445,10.0.0.1:5900 wicks healthcheck
```

## Errors and exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | The command failed |
| `2` | Bad usage: no command, an unknown command, or `compute` with no file |

A failed `compute` writes one JSON object to stderr:

```json
{
  "error": "invalid_indicator",
  "message": "indicator 'macd': fast must be less than slow"
}
```

| `error` | Cause |
| --- | --- |
| `invalid_request` | The input, CSV or flags are not valid |
| `io` | A file could not be read, or is not UTF-8 |
| `unknown_indicator` | An indicator type does not exist |
| `invalid_indicator` | A parameter is unknown or invalid |
| `insufficient_bars` | Too few bars; the object also has `available` and `deficits`, as in the [HTTP error](./api.md#insufficient-bars) |
| `computation_failed` | An indicator failed while computing |
