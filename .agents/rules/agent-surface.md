# Agent surface

Applies to `.agents/skills/`, `.agents/plugins/`, `.agents/.claude-plugin/`, `.agents/.codex-plugin/`, `cli/serve_tools.blood` and `server.json`.

- **AGS1** The indicator list in `.agents/skills/blood-wicks/SKILL.md` equals the sorted `KINDS` in `wicks/src/registry.blood`.
- **AGS2** The skill names the image `psyb0t/blood-wicks`, which the publish job pins to the release digest. A new skill directory is added to `skill_names` in `pipeline.yml`.
- **AGS3** The MCP tools are `health`, `list_indicators`, `metadata` and `compute`, with wickworks' names, descriptions and schemas.
- **AGS4** Examples use placeholders such as `SYMBOL_X`.
- **AGS5** The OpenClaw plugin (`.agents/plugins/blood-wicks/`) is MIT, unlike the WTFPL repository. `bin/cli.js` only proxies stdio through `mcp-remote` to `$BLOOD_WICKS_URL/mcp` and adds `Authorization: Bearer $BLOOD_WICKS_TOKEN` when set; it never prints the token. Its `package.json` and `openclaw.plugin.json` keep version `0.0.0`, which the ClawHub publish job replaces. `.agents/.codex-plugin/plugin.json` carries the release version.
