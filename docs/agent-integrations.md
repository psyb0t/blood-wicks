---
title: "Agent integrations"
description: "The blood-wicks agent skill and how to connect coding agents to a running blood-wicks server over MCP or the HTTP API."
---

# Agent integrations

The repository ships an agent skill in [`.agents/skills/blood-wicks/`](https://github.com/psyb0t/blood-wicks/tree/main/.agents/skills/blood-wicks). It teaches an agent the HTTP API, the MCP endpoint, the command line, the indicator names and the errors. The skill holds no computation code, so start a server first ([Install and run](./deployment.md)) or let the agent use the command-line tool.

## The skill

Any agent that reads `.agents/skills/` picks the skill up in a clone of the repository. Releases also publish it to [ClawHub](https://clawhub.ai), so OpenClaw can install it:

```bash
openclaw skills install @psyb0t/blood-wicks
```

The skill reads the server's base URL from `BLOOD_WICKS_URL`, with `http://localhost:8000` as the default.

## MCP

Any client that speaks remote streamable HTTP can use the [MCP endpoint](./mcp.md). With Claude Code:

```bash
claude mcp add --transport http blood-wicks http://localhost:8000/mcp
```

The tools are `health`, `list_indicators`, `metadata` and `compute`.

## OpenClaw and other stdio clients

Some agents can only start a local MCP server that talks over standard input and output. The `@psyb0t/blood-wicks` plugin in [`.agents/plugins/blood-wicks/`](https://github.com/psyb0t/blood-wicks/tree/main/.agents/plugins/blood-wicks) is a small bridge for them: it forwards everything to `$BLOOD_WICKS_URL/mcp`. Releases publish it to ClawHub:

```bash
openclaw plugins install clawhub:@psyb0t/blood-wicks
```

Set `BLOOD_WICKS_URL` in the plugin's environment, and `BLOOD_WICKS_TOKEN` if a proxy in front of blood-wicks wants a bearer token.

## Claude Code and Codex plugins

[`.agents/.claude-plugin/plugin.json`](https://github.com/psyb0t/blood-wicks/blob/main/.agents/.claude-plugin/plugin.json) and [`.agents/.codex-plugin/plugin.json`](https://github.com/psyb0t/blood-wicks/blob/main/.agents/.codex-plugin/plugin.json) let Claude Code and Codex install the repository's `.agents/` directory as a plugin, which brings the skill with it. The Claude Code plugin asks for the server URL when you install it.

## Tokens

blood-wicks has no authentication. If a reverse proxy in front of it requires a token, configure the header in your client; blood-wicks itself ignores it.
