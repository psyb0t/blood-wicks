# blood-wicks

[![CI](https://github.com/psyb0t/blood-wicks/actions/workflows/pipeline.yml/badge.svg?branch=main)](https://github.com/psyb0t/blood-wicks/actions/workflows/pipeline.yml)
[![version](https://raw.githubusercontent.com/psyb0t/blood-wicks/badges/version.svg)](https://github.com/psyb0t/blood-wicks/releases)
[![license](https://raw.githubusercontent.com/psyb0t/blood-wicks/badges/license.svg)](LICENSE)
[![Docker Pulls](https://img.shields.io/docker/pulls/psyb0t/blood-wicks?style=flat-square)](https://hub.docker.com/r/psyb0t/blood-wicks)

Technical indicators and market-structure objects from OHLCV bars. You send bars and the list of indicators you want, and you get exactly those back. No database, no market data of its own, no trading signals.

blood-wicks is my port of [wickworks](https://github.com/psyb0t/docker-wickworks) to the [Blood](https://github.com/anomalyco/blood) programming language: the same 67 indicator types, the same HTTP and MCP interface, plus a command-line tool and a Blood library. It ships as one binary in a distroless image of about 26 MB.

## Contents

- [What's inside](#whats-inside)
- [Quick start](#quick-start)
- [How it compares with wickworks](#how-it-compares-with-wickworks)
- [MCP and agents](#mcp-and-agents)
- [Documentation](#documentation)
- [Development](#development)
- [Sponsor](#sponsor)
- [License](#license)

## What's inside

| Category | What you can ask for |
| --- | --- |
| **Trend** | SMA, EMA and 16 other moving averages, VWAP, Donchian channels, Ichimoku, Aroon, Vortex, ADX, supertrend, PSAR, chandelier exit |
| **Momentum** | RSI, MACD, Stochastic, StochRSI, MFI, CCI, Williams %R, ROC, MOM, TSI, TRIX, UO, Fisher |
| **Volatility** | ATR, NATR, Bollinger Bands, Keltner Channels, TTM Squeeze |
| **Volume** | OBV, AD, ADOSC, CMF, KVO |
| **Smart Money Concepts** | Order blocks, fair value gaps, BOS/CHoCH, swing levels, support and resistance, liquidity, retracements, sessions, previous-period high and low |
| **Summaries** | Price, levels, momentum, volume, position and slope on the last bar |

All response field names are camelCase, and `NaN` comes out as `null`. Bars are in UTC.

## Quick start

Compute from a CSV file, no server needed:

```bash
docker run --rm -i psyb0t/blood-wicks compute - \
  --indicators '{"rsi":true,"macd":true}' < bars.csv
```

`bars.csv` starts with the header `time,open,high,low,close,volume`, then one bar per line, oldest first, with `time` in unix seconds.

Or run the server:

```bash
docker run --rm -p 127.0.0.1:8000:8000 psyb0t/blood-wicks
```

```bash
curl -s -X POST http://localhost:8000/ \
  -H 'Content-Type: application/json' \
  -d @request.json
```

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
    "orderBlocks": true
  }
}
```

The request above shows one bar to keep it short. Send enough bars for what you ask for (at least 50 for the Smart Money Concepts outputs); if you don't, the 400 lists every short indicator at once. There is no authentication, so keep the port on loopback or behind a proxy that does it.

## How it compares with wickworks

Outputs are checked against wickworks v0.9.0 on real market bars: 2079 output checks, 546 refused requests and 150 REST and MCP cases, none failing. In a rough benchmark on one busy machine (5000 bars with RSI, MACD and EMA, 2 workers each), the server answered about 220 requests per second against 13.5 for wickworks with one client, and about 406 against 24 with four. The [compatibility page](https://psyb0t.github.io/blood-wicks/compatibility/) lists every difference.

## MCP and agents

The server also answers [MCP](https://modelcontextprotocol.io) at `/mcp` on the same port, with the tools `health`, `list_indicators`, `metadata` and `compute`:

```bash
claude mcp add --transport http blood-wicks http://localhost:8000/mcp
```

The [agent skill](.agents/skills/blood-wicks/SKILL.md) is also published to ClawHub with each release:

```bash
openclaw skills install @psyb0t/blood-wicks
```

Agents that only start local stdio servers can use the `@psyb0t/blood-wicks` bridge plugin instead, see [Agent integrations](docs/agent-integrations.md).

## Documentation

The full documentation is at **[psyb0t.github.io/blood-wicks](https://psyb0t.github.io/blood-wicks/)**.

| Page | What it covers |
| --- | --- |
| [Install and run](docs/deployment.md) | Docker, Compose, image tags, building from source |
| [Configuration](docs/configuration.md) | Every environment variable |
| [Command line](docs/cli.md) | `wicks compute`, input formats, exit codes |
| [Blood library](docs/library.md) | Calling the computation from Blood code |
| [REST API](docs/api.md) | Routes, request and response shapes, errors |
| [Indicator reference](docs/indicators.md) | Every series indicator with parameters and outputs |
| [SMC and summaries](docs/smc.md) | Order blocks, gaps, structure, sessions and summaries |
| [MCP server](docs/mcp.md) | The `/mcp` endpoint |
| [Security](docs/security.md) | No authentication, exposure, input limits |
| [Troubleshooting](docs/troubleshooting.md) | Error messages and fixes |
| [Architecture](docs/architecture.md) | How a request is processed |

## Development

Docker and Make are all you need.

```bash
make help   # list targets
make run    # build the image and serve on 127.0.0.1:8000
make lint
make test   # Blood unit tests and the parity checks against wickworks
```

See the [development page](docs/development.md) for the rest, and the [changelog](CHANGELOG.md).

## Sponsor

<a href="https://www.buymeacoffee.com/psyb0t"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-blue.png" alt="Buy Me a Coffee" height="60" width="217"></a>

## License

WTFPL, see [LICENSE](LICENSE). The indicator math is ported from pandas-ta, smartmoneyconcepts, pandas and NumPy, and the binary includes the Blood standard library and packages; their notices are in [THIRD_PARTY.md](THIRD_PARTY.md).
