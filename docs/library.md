---
title: "Blood library"
description: "Use the wicks package from Blood code to parse bars and indicator specs and compute them in your own process, with no server and no capabilities."
---

# Blood library

The `wicks` package in [`wicks/`](https://github.com/psyb0t/blood-wicks/tree/main/wicks) is the computation without the server. It declares no capabilities (`caps: []`), so it cannot touch files, the network, the clock or the environment. It takes values and returns a string.

It is built and tested with Blood 0.0.28.

## Add the package

```bash
blood pkg add github:psyb0t/blood-wicks@v0.1.0 --path wicks
```

## Example

This program reads bars from a CSV string, computes a 2-bar simple moving average and prints the response JSON.

`package.blood`:

```blood
Package {
    name: "app"
    src: "."
    entry: "app.main"
    caps: [Stdio]
    deps: [
        Dep { name: "wicks" }
    ]
}
```

`main.blood`:

```blood
namespace app

priv const BARS: str = "time,open,high,low,close,volume\n1,10,12,9,11,100\n2,11,13,10,12,120\n3,12,14,11,13,90\n"

fn run() -> str fails { wicks.RequestError, wicks.ComputeError } {
    let request = wicks.Request {
        symbol: "SYMBOL_X",
        timeframe: "H1",
        bars: wicks.parse_csv_bars(BARS)?,
        specs: wicks.parse_specs_text(r#"{"sma":{"length":2}}"#)?,
    }
    wicks.compute(move request, wicks.DEFAULT_MIN_BARS)?
}

pub fn main() needs { std.sys.Stdio } {
    let body = run() catch {
        wicks.RequestError.Schema { message } => return std.sys.Stdio.eprintln(message),
        wicks.RequestError.Invalid { message } => return std.sys.Stdio.eprintln(message),
        wicks.ComputeError.Unknown { message } => return std.sys.Stdio.eprintln(message),
        wicks.ComputeError.Invalid { message } => return std.sys.Stdio.eprintln(message),
        wicks.ComputeError.InsufficientBars { message, .. } => return std.sys.Stdio.eprintln(message),
        wicks.ComputeError.Internal { message } => return std.sys.Stdio.eprintln(message),
    }
    body.push("\n")
    std.sys.Stdio.write_out(std.bytes.of_str(body)) catch {
        std.sys.IoError { .. } => std.sys.Stdio.eprintln("could not write the response"),
    }
}
```

Output:

```json
{
  "symbol": "SYMBOL_X",
  "timeframe": "H1",
  "candles": 3,
  "sma": [null, 11.5, 12.5]
}
```

The program prints it on one line; it is indented here for reading.

## Main functions

| Function or type | What it does |
| --- | --- |
| `wicks.parse_request(text)` | Parses a [`POST /` body](./api.md#post-) into a `Request` |
| `wicks.parse_csv_bars(text)` | Parses [CSV bars](./cli.md#from-a-csv-of-bars) into `Bars` |
| `wicks.parse_specs_text(text)` | Parses an [`indicators` object](./api.md#the-indicators-object) from JSON text; `wicks.parse_specs(value)` takes a parsed `std.json.Value` |
| `wicks.Bars.with_capacity(n)`, `wicks.Bars.push(...)` | Builds bars from numbers you already have |
| `wicks.Request` | `symbol`, `timeframe`, `bars` and `specs` |
| `wicks.compute(move request, min_bars)` | Computes every spec and returns the response JSON |
| `wicks.DEFAULT_MIN_BARS` | 50, the server's default `MIN_BARS` |
| `wicks.RequestError` | `Schema` (the input has the wrong shape) or `Invalid` (a value is refused) |
| `wicks.ComputeError` | `Unknown`, `Invalid`, `InsufficientBars` or `Internal`, matching the [HTTP errors](./api.md#errors) |

`compute` trusts the bars it is given: `parse_request` and `parse_csv_bars` check them, `Bars.push` does not. Checking that the request has at least one bar and one indicator, and limiting its size, is the caller's job.

The package also exports the individual indicator functions, such as `rsi`, `ema` and `bbands`. Before 1.0 their signatures may change between minor versions.
