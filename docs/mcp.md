---
title: "MCP server"
description: "The blood-wicks Model Context Protocol server, stateless streamable HTTP at /mcp with health, list_indicators, metadata and compute tools, and client setup."
---

# MCP server

`wicks serve` answers the [Model Context Protocol](https://modelcontextprotocol.io) at `/mcp` on the same port as the REST API, so an agent can compute indicators without a REST client. There is nothing to enable.

The server uses the streamable HTTP transport in stateless mode with JSON responses. Every call stands alone: no `initialize` handshake is required, no session is kept, and responses are plain JSON. Both `/mcp` and `/mcp/` work.

The server name in `initialize` is `wickworks` and the tools are wickworks' tools, so a client set up for wickworks works unchanged. The reported version is the blood-wicks version.

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `health` | none | `{ ok, version }`, the same as [`GET /health`](./api.md#get-health) |
| `list_indicators` | none | `{ indicators: [...] }`, every type `compute` accepts, sorted |
| `metadata` | none | The output catalog, the same as [`GET /metadata`](./api.md#get-metadata) |
| `compute` | `bars`, `indicators`, `timeframe` (optional), `symbol` (optional) | The same envelope as [`POST /`](./api.md#post-) |

`compute` applies the same [request rules](./api.md#request-fields) and [indicator specs](./api.md#the-indicators-object) as the REST API and returns the same JSON for the same input. `bars` and `indicators` may also be strings holding JSON.

## Connect a client

Clients that support remote streamable-HTTP servers connect straight to the endpoint. With Claude Code:

```bash
claude mcp add --transport http blood-wicks http://localhost:8000/mcp
```

## Raw JSON-RPC

Because the server is stateless, you can call a tool with a single POST:

```bash
curl -s http://localhost:8000/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
      "name": "health",
      "arguments": {}
    }
  }'
```

```json
{
  "jsonrpc": "2.0",
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\n  \"ok\": true,\n  \"version\": \"0.2.0\"\n}"
      }
    ],
    "structuredContent": {
      "ok": true,
      "version": "0.2.0"
    },
    "isError": false
  },
  "id": 1
}
```

`Content-Type` must be `application/json` and `Accept` must include `application/json`; a bare `*/*` is refused with 406. A `compute` call carries the bars and indicators in `arguments`:

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/call",
  "params": {
    "name": "compute",
    "arguments": {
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
        "rsi": true
      }
    }
  }
}
```

## Errors

A failed tool call still answers HTTP 200. The result has `isError: true` with the message as text:

```json
{
  "jsonrpc": "2.0",
  "result": {
    "content": [
      {
        "type": "text",
        "text": "Error executing tool compute: insufficient_bars: insufficient bars: have 1, but: rsi (type=rsi) needs 15 (available=1, deficits=[{'outputKey': 'rsi', 'type': 'rsi', 'required': 15, 'available': 1}])"
      }
    ],
    "isError": true
  },
  "id": 2
}
```

The messages match wickworks' word for word: empty bars or indicators, too many bars (`too many bars: N > MAX_BARS=5000`), a validation report for arguments of the wrong shape (`1 validation error for computeArguments ...`), `invalid request: ...` with the validation report where REST would answer 422, unknown indicator types and parameters, insufficient bars, and the exception text when a computation fails. The [troubleshooting page](./troubleshooting.md) lists them.

## Transport errors

| Status | When |
| --- | --- |
| 400 | `Content-Type` is not JSON, the body is not a JSON-RPC message, or the `mcp-protocol-version` header names an unsupported version |
| 405 | `DELETE` or another method. There are no sessions |
| 406 | `Accept` does not include the media type the request needs |
| 413 | The body is over the [size limit](./configuration.md#request-body-limit) |

A `GET` that accepts `text/event-stream` opens an event stream. The server never sends anything on it, because every answer comes back on its `POST`.

The supported protocol versions are `2024-11-05`, `2025-03-26`, `2025-06-18` and `2025-11-25`.

## Access control

The MCP endpoint has no authentication, like the rest of the server. Put access control in a reverse proxy; see [Security](./security.md).
