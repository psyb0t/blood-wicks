---
title: "Troubleshooting"
description: "blood-wicks error messages with their causes and fixes, covering insufficient bars, too many bars, unknown indicators and parameters, bar validation, CSV input and MCP."
---

# Troubleshooting

Each entry gives the message as blood-wicks sends it, what causes it and the fix. Over REST the message is in `detail`; over [MCP](./mcp.md) the same text comes back in an `isError` result, prefixed with `Error executing tool compute:`; the [command line](./cli.md#errors-and-exit-codes) puts it in `message`.

## 400: insufficient bars

```text
insufficient bars: have 30, but: slowSma (type=sma) needs 200, longRsi (type=rsi) needs 51
```

One or more requested indicators need more history than you sent. The body also has a `deficits` array with `outputKey`, `type`, `required` and `available` for each one; see [insufficient bars](./api.md#insufficient-bars).

Fix: send at least the largest `required` value, or shorten the indicator's lengths. Every SMC output and summary needs `MIN_BARS` (default 50).

## A series comes back empty or ends in null

The request passed, but the series is `[]` or its last value is `null`. A few types are accepted before they have enough bars to produce a value; see [warm-up past the minimum](./indicators.md#warm-up-past-the-minimum).

Fix: send more bars.

## 400: unknown indicator type

```text
unknown indicator type 'foo' for output 'foo'
```

The output key, or its `type`, is not a known indicator. Types are case sensitive: `orderBlocks`, not `orderblocks`. A key you invent as an output name needs a `type`:

```json
{
  "fastRsi": {
    "type": "rsi",
    "length": 7
  }
}
```

Fix: use a name from the [indicator reference](./indicators.md) or [SMC page](./smc.md), or call the MCP `list_indicators` tool.

## 400: unknown parameters

```text
indicator 'rsi': unknown parameters: len
```

The spec has a parameter the indicator does not take. It is refused instead of ignored, so a typo never runs with the default by accident.

Fix: use the parameter names from the indicator's table. `type` is not a parameter of the indicator; everything else in the object is.

## 400: invalid parameter values

```text
indicator 'macd': fast must be less than slow
```

Other messages of this kind:

- `<name> must be a positive integer` (lengths and windows)
- `<name> must be a positive finite number` (multipliers, `std`, `af`, `rangePercent`)
- `<name> must be a non-empty string`
- `sessionOffset is not a valid duration`
- `fast, medium, and slow must increase` (`uo`)
- `tenkan, kijun, and senkou must increase` (`ichimoku`)
- `step must not exceed max` (`psar`)
- `rangePercent must not exceed 1` (`liquidity`)
- `timeFrame must be one of: ...` (`previousHighLow`)
- `session must be one of: ...` (`sessions`)
- `startTime must use UTC HH:MM`, `endTime must use UTC HH:MM`
- `Custom session requires startTime and endTime`
- `startTime and endTime are only valid for Custom session`

Each message starts with `indicator '<output key>':`, so you know which entry to fix.

## 400: empty bars or indicators

```text
bars must not be empty
```

```text
indicators must not be empty
```

Fix: send at least one bar and at least one indicator.

## 413: too many bars or body too large

```text
too many bars: 6000 > MAX_BARS=5000
```

```text
request body too large: the limit is 3608576 bytes
```

Fix: send fewer bars, or raise [`MAX_BARS`](./configuration.md) on the server, which raises both limits.

## 422: validation

A 422 `detail` is a list with one entry per problem. Each entry's `loc` is the path to the field and `msg` says what is wrong. The common ones:

| `loc` | `msg` | Cause |
| --- | --- | --- |
| `["body"]` | `Value error, bar times must be strictly increasing and unique` | Two bars share a `time`, or the bars are not oldest first |
| `["body", "bars", 0]` | `Value error, high must be greater than or equal to low` | A bar has `high < low` |
| `["body", "bars", 0]` | `Value error, open must be between low and high` | `open` lies outside the bar's range; `close` gets the same message |
| `["body", "bars", 0, "open"]` | `Input should be greater than 0` | A price is zero or negative |
| `["body", "bars", 0, "volume"]` | `Input should be greater than or equal to 0` | `volume` is negative |
| `["body", "bars", 0, "volume"]` | `Field required` | A bar is missing a field |
| `["body", "bars", 0, "tickVolume"]` | `Extra inputs are not permitted` | An unknown bar field |
| `["body", "x"]` | `Extra inputs are not permitted` | An unknown top-level field |
| `["body", "indicators"]` | `Value error, indicator 'rsi' must be true or an object` | A spec is `false`, a string or a number |
| `["body", "symbol"]` | `String should have at most 128 characters` | A label is too long |
| `["body", 9]` | `JSON decode error` | The body is not JSON; `ctx.error` says why and the number is the position |
| `["body"]` | `Input should be a valid dictionary or object to extract fields from` | The `Content-Type` header is missing or not JSON, or the body is not an object |

Fix the data, or map your vendor's volume field to `volume` before sending.

## 500: indicator computation failed

```text
indicator computation failed
```

wickworks fails with 500 on a few requests that pass its checks, and blood-wicks answers them the same way:

- `length` 1 for `sma`, `vwma`, `bbands`, `swma`, `fwma` or `trima`
- `length` 1 for `kama` with 30 bars or more, and for `hma` with 3 to 9 bars
- `d` 1 for `stoch`, and `k` or `d` 1 for `stochrsi`
- `bbLength` or `kcLength` 1 for `squeeze`
- `vwap` with `bands` on a single bar
- SMC outputs and summaries on a single bar, which only happens when `MIN_BARS` is 1
- an absurdly large `swingLength` for `liquidity` or `retracements`, or an absurdly large VWAP session offset

Fix: use a length of at least 2, or send more bars. For anything else, open an issue with the request body.

## CSV input is refused

```text
csv: header needs time, open, high, low and close
```

The first line must name those columns. See [CSV rules](./cli.md#from-a-csv-of-bars).

## The container cannot read a mounted file

`wicks compute` in Docker reports `could not read the input` when the file is not readable by user 65532. Make the file world-readable (`chmod a+r`), or pipe it through stdin with `-` and `docker run -i`.

## An MCP client gets 406, 404 or 405

A 406 means the client did not send `Accept: application/json`. Use `http://<host>:8000/mcp` or `/mcp/`; other paths are 404. A `GET` for an event stream opens a stream the server never writes to; send requests as `POST`.
