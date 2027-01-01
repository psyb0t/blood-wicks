#!/usr/bin/env node
// blood-wicks MCP bridge: forwards MCP over stdio to the streamable HTTP
// endpoint of a running blood-wicks server ($BLOOD_WICKS_URL/mcp), adding
// $BLOOD_WICKS_TOKEN as a bearer token when a proxy in front requires one.
//
// stdout is the MCP protocol channel, so the only output here is the fatal
// setup message on stderr. The token goes to the proxy as a header argument
// and is never printed.
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

const MCP_PATH = "/mcp";
const ENV_URL = "BLOOD_WICKS_URL";
const ENV_TOKEN = "BLOOD_WICKS_TOKEN";
const PROXY_MODULE = "mcp-remote/dist/proxy.js";
const EXIT_SETUP_FAILED = 1;

const base = process.env[ENV_URL];

if (!base) {
  console.error(
    `[blood-wicks-mcp] Missing ${ENV_URL}.

Point this bridge at your running blood-wicks server, for example:
  export ${ENV_URL}=http://localhost:8000

blood-wicks is self-hosted, see https://github.com/psyb0t/blood-wicks`,
  );
  process.exit(EXIT_SETUP_FAILED);
}

const url = `${base.replace(/\/+$/, "")}${MCP_PATH}`;
const token = process.env[ENV_TOKEN];
const proxyEntry = require.resolve(PROXY_MODULE);

const args = [proxyEntry, url, "--transport", "http-only"];
if (token) {
  args.push("--header", `Authorization: Bearer ${token}`);
}
args.push(...process.argv.slice(2));

const result = spawnSync(process.execPath, args, { stdio: "inherit" });
process.exit(result.status ?? EXIT_SETUP_FAILED);
