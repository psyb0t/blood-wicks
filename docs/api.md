---
title: "REST API"
description: "The blood-wicks HTTP API with GET /health, GET /metadata and POST /, the bar and indicator request shapes, the response envelope and every error status."
---

# REST API

Three routes plus the [MCP endpoint](./mcp.md), no authentication, JSON in and out. Every field name in a response is camelCase. The routes, request shapes and status codes are those of wickworks; [compatibility](./compatibility.md) lists the differences.

| Route | Method | What it does |
| --- | --- | --- |
| `/` | `POST` | Compute indicators from bars |
| `/health` | `GET` | Liveness and version |
| `/metadata` | `GET` | Labels and descriptions of every output |
| `/mcp` | `POST` | MCP over streamable HTTP |
| `/docs` | `GET` | Interactive API reference page |
| `/redoc` | `GET` | Read-only API reference page |
| `/openapi.json` | `GET` | OpenAPI description of these routes |

`/health/`, `/metadata/`, `/docs/` and `/redoc/` redirect with 307 to the path without the slash. Any other path is 404, and a wrong method is 405.

## GET /health

```bash
curl -s http://localhost:8000/health
```

```json
{
  "ok": true,
  "version": "0.2.0"
}
```

`version` is the blood-wicks version.

## GET /metadata

Returns a static catalog with a label, description and unit for every output path `POST /` can produce. A frontend or report builder can fetch it once and cache it.

```bash
curl -s http://localhost:8000/metadata
```

```json
{
  "version": 1,
  "count": 208,
  "entries": {
    "rsi": {
      "label": "RSI",
      "displayName": "Relative Strength Index",
      "description": "Ratio of average gains to average losses over the lookback window.",
      "interpretation": ">70 overbought (potential reversal lower); <30 oversold (potential bounce). 50 = no edge. Divergences with price flag exhaustion.",
      "unit": "0–100",
      "category": "momentum"
    }
  }
}
```

The `entries` object above is cut to one entry. `version` is the catalog format version, not the service version. Keys in `entries` are dot paths into a response: a top-level output (`rsi`, `orderBlocks`), a field of a compound output (`macd.hist`, `momentum.macdHist`), or a field inside array elements (`orderBlocks[].type`). `category` is one of `trend`, `momentum`, `volatility`, `volume`, `smc`, `range`, `summary`, `structure`.

To look up a path from a live response, try in this order:

1. The exact path (`momentum.macdHist`).
2. The path with array indexes replaced by `[]` (`retracements[42].Direction` becomes `retracements[].Direction`).
3. The last segment on its own (`macdHist`).

The keys follow output types, not your output names. A custom output name such as `rsi21` is looked up through its type, `rsi`.

## POST /

Send bars and the indicators you want. The response holds only what you asked for.

```bash
curl -s -X POST http://localhost:8000/ \
  -H 'Content-Type: application/json' \
  -d @request.json
```

with `request.json`:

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
    "rsi": true,
    "rsi21": {
      "type": "rsi",
      "length": 21
    },
    "stochFast": {
      "type": "stoch",
      "k": 5,
      "d": 3,
      "smoothK": 3
    },
    "macd": true,
    "orderBlocks": true
  }
}
```

The `bars` array above shows one bar to keep the example short. A real request needs enough bars for every indicator it names; see [insufficient bars](#insufficient-bars).

The `Content-Type` header must be `application/json` (or `application/...+json`).

### Request fields

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `bars` | array of bars | yes | OHLCV bars, oldest first. At most `MAX_BARS` (default 5000). |
| `indicators` | object | yes | Output name to spec, at least one entry. See [the indicators object](#the-indicators-object). |
| `symbol` | string | no | Your instrument label, up to 128 characters. Echoed back unchanged. Default `""`. |
| `timeframe` | string | no | Your chart interval label, such as `H4`, up to 32 characters. Echoed back unchanged. It is not parsed, and bars are never resampled; calculations use only the bar values and timestamps. Default `""`. |

Any other top-level field is rejected with 422.

### Bars

| Field | Type | Rules |
| --- | --- | --- |
| `time` | integer | UTC unix seconds, `>= 0`. Strictly increasing across the array, so no duplicates and no out-of-order bars. |
| `open`, `high`, `low`, `close` | number | Finite and greater than 0. `low <= open <= high`, `low <= close <= high`. |
| `volume` | number | Required. Finite and `>= 0`. |

`volume` is whatever activity series you choose: exchange volume, tick volume, trade count. It is treated as one number per bar. Fields other than these six are rejected with 422.

### The indicators object

Each entry maps an output name (the key) to a spec:

- `true` runs the indicator with default parameters. The key is also the indicator type.
- `{ ...params }` runs the indicator named by the key with those parameters.
- `{ "type": "<name>", ...params }` runs the indicator `<name>` under your own output name. This is how you run the same indicator several times with different settings.

```json
{
  "rsi": true,
  "rsi21": {
    "type": "rsi",
    "length": 21
  },
  "stochA": {
    "type": "stoch",
    "k": 5,
    "d": 3
  },
  "stochB": {
    "type": "stoch",
    "k": 21,
    "d": 7
  }
}
```

The response contains `rsi`, `rsi21`, `stochA` and `stochB`, in the order you asked for them.

Parameters are checked before anything is computed. An unknown parameter name, a wrong type, a non-positive length or an inconsistent combination (MACD `fast` not below `slow`, for example) is a 400 that names the output key. Most parameters also accept a snake_case spelling (`smooth_k` for `smoothK`); the [indicator reference](./indicators.md) and [SMC page](./smc.md) list both. Those two pages cover every type, and the MCP `list_indicators` tool returns the list at runtime.

### Response

```json
{
  "symbol": "SYMBOL_X",
  "timeframe": "H1",
  "candles": 300,
  "rsi": [null, null, 61.662137478335254, 60.9187902109813],
  "stochFast": {
    "k": [null, 27.734488750099562],
    "d": [null, 32.72630473499031]
  },
  "macd": {
    "macd": [null, 0.0011595122874938912],
    "signal": [null, 0.0010061843242014739],
    "hist": [null, 0.00015332796329241738]
  }
}
```

The arrays are cut short here; a real series has one value per bar.

| Field | Type | Description |
| --- | --- | --- |
| `symbol` | string | Echo of the request field |
| `timeframe` | string | Echo of the request field |
| `candles` | integer | Number of bars processed |
| one key per requested output | varies | The output's return shape, documented per indicator |

Output names are converted to camelCase, so an output named `fast_rsi` comes back as `fastRsi`. An output named `symbol`, `timeframe` or `candles` replaces that field.

### Value shapes

Most outputs use one of these:

- **Series:** an array with one `number` or `null` per input bar, aligned with `bars`. Positions before the indicator has enough history (the warm-up) are `null`. A type that needs [more bars than its stated minimum](./indicators.md#warm-up-past-the-minimum) returns an empty array until then.
- **Flag series:** one value per bar, `0` or `1`.
- **Direction series:** one value per bar, `1` for bullish or long and `-1` for bearish or short.

Flag and direction values are written as `1.0`, `0.0` and `-1.0`. Compare them as numbers.

`NaN` and infinity never appear in a response. They become `null`. Series values keep full float precision; the summaries round to six decimal places.

## Errors

| Status | When |
| --- | --- |
| 400 | `bars` is empty, `indicators` is empty, an indicator type is unknown, a parameter is unknown or invalid, there are too few bars for one or more requested indicators, or the body cannot be read (`There was an error parsing the body`): not UTF-8, nested more than about 9980 levels deep, or holding an integer over 4300 digits |
| 413 | More than `MAX_BARS` bars, or a body over the [size limit](./configuration.md#request-body-limit) |
| 422 | The body is not valid JSON, or fails validation: a missing or extra field, a wrong type, a non-positive price, impossible candle prices, bar times not strictly increasing, a spec that is neither `true` nor an object, or a `Content-Type` that is missing or not JSON |
| 500 | An indicator failed while computing: `{"detail": "indicator computation failed"}`. A plain-text `Internal Server Error` means the request could not be answered at all: a 422 that would have to write back `NaN`, an infinity or more than about 970 levels of nesting, or a bar `time` too large to be a date |

The checks run in this order: content type and body shape (422), bar count (413), empty `bars` or `indicators` (400), then the indicators themselves. Every message is listed with its fix on the [troubleshooting page](./troubleshooting.md).

Every error body carries `detail`, which is a string except for [insufficient bars](#insufficient-bars):

```json
{
  "detail": "indicator 'macd': fast must be less than slow"
}
```

A 422 lists every field that failed. `loc` is the path to the field, `input` is the value that was sent, and `ctx` holds the limit when there is one:

```json
{
  "detail": [
    {
      "type": "greater_than_equal",
      "loc": ["body", "bars", 0, "volume"],
      "msg": "Input should be greater than or equal to 0",
      "input": -1,
      "ctx": {
        "ge": 0.0
      }
    }
  ]
}
```

A body that is not valid JSON gets one entry, with the character position in `loc`:

```json
{
  "detail": [
    {
      "type": "json_invalid",
      "loc": ["body", 9],
      "msg": "JSON decode error",
      "input": {},
      "ctx": {
        "error": "Expecting value"
      }
    }
  ]
}
```

### Insufficient bars

Every indicator needs a minimum number of bars. Every requested output is checked before anything is computed. If any is short, the request fails with 400 and a body that lists every short output at once, so you can fix the whole request in one go:

```json
{
  "detail": {
    "error": "insufficient_bars",
    "message": "insufficient bars: have 30, but: slowSma (type=sma) needs 200, longRsi (type=rsi) needs 51",
    "available": 30,
    "deficits": [
      {
        "outputKey": "slowSma",
        "type": "sma",
        "required": 200,
        "available": 30
      },
      {
        "outputKey": "longRsi",
        "type": "rsi",
        "required": 51,
        "available": 30
      }
    ]
  }
}
```

The minimum comes from the parameters: `sma` needs `length` bars, `rsi` needs `length + 1`, `macd` needs `slow + signal`. The [indicator reference](./indicators.md) lists the rule for each type, and the [few types that need more bars for a value](./indicators.md#warm-up-past-the-minimum). Every SMC output and every summary needs `MIN_BARS` (default 50).
