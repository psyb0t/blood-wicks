# @psyb0t/blood-wicks

An OpenClaw plugin that connects your agent to a self-hosted [blood-wicks](https://github.com/psyb0t/blood-wicks) server over the [Model Context Protocol](https://modelcontextprotocol.io) (MCP), the protocol AI agents use to call tools.

blood-wicks already serves MCP over HTTP at `/mcp`. This package is a small bridge, built on [`mcp-remote`](https://www.npmjs.com/package/mcp-remote), for agents that can only start local servers that talk over standard input and output. It forwards everything to your running blood-wicks server and adds a bearer token when your endpoint needs one.

The plugin computes nothing itself. It connects to a blood-wicks server that you run; the [blood-wicks repository](https://github.com/psyb0t/blood-wicks) shows how to start one with Docker.

## Tools

- `compute`: send OHLCV candlestick bars and the indicators you want, get the computed values back, the same response as the REST `POST /`.
- `list_indicators`: the indicator types you can request.
- `metadata`: a readable catalog of every output `compute` can produce. It only changes between blood-wicks versions, so cache it.
- `health`: whether the server is up, and its version.

## Configuration

| Environment variable | Required | Description |
| --- | --- | --- |
| `BLOOD_WICKS_URL` | yes | Base URL of your running blood-wicks server, such as `http://localhost:8000`. The bridge appends `/mcp`. |
| `BLOOD_WICKS_TOKEN` | no | Bearer token, only if a reverse proxy in front of blood-wicks requires one. blood-wicks itself has no authentication. |

## Install

Install it into your OpenClaw agent from ClawHub:

```bash
openclaw plugins install clawhub:@psyb0t/blood-wicks
```

Then set `BLOOD_WICKS_URL`, and `BLOOD_WICKS_TOKEN` if your endpoint needs it, in the plugin's environment.

## Without the bridge

If your MCP client can connect to remote HTTP servers, you don't need this plugin. Point the client at `$BLOOD_WICKS_URL/mcp`, with an `Authorization: Bearer <token>` header if your proxy requires one.

## License

MIT. See [LICENSE](LICENSE).
