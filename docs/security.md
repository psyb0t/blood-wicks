---
title: "Security"
description: "What blood-wicks can reach and store, why it has no authentication, its input limits, the container it runs in and what to set up before exposing it."
---

# Security

blood-wicks is built to sit on a private network or behind your own proxy. Read this page before you publish its port anywhere other people can reach.

## No authentication

There is no authentication on the REST API or the MCP endpoint, and no setting that turns it on. Anyone who can reach the port can call everything.

Bind the port to loopback unless something else needs it:

```bash
docker run --rm -p 127.0.0.1:8000:8000 psyb0t/blood-wicks:latest
```

The repository's `docker-compose.yml` and `make run` bind to loopback. To reach the server from other machines, put a reverse proxy or a VPN in front that does the authentication.

The server also does not check the `Host` header, so it works behind any hostname. A web page open in a browser on the same machine could try to reach a server bound to localhost through DNS rebinding. All it could do is run computations, since there is nothing to read or change, but it is another reason to keep the server off machines where you browse the web, or behind a proxy that checks `Host`.

## What it can reach and store

- **No outbound network.** The server never fetches market data or calls another service. It computes on the bars in the request and returns numbers. `wicks healthcheck` connects to `127.0.0.1`, and to the addresses in `HEALTHCHECK_REQUIRE_TCP` when you set it. It opens a connection to each, sends nothing and closes it.
- **No storage.** The server writes no files and keeps nothing between requests.
- **Logs.** One line per request with method, path (without the query string), status and duration. Bodies and headers are never logged.
- **Files.** `wicks compute` reads the files you name and writes only to stdout and stderr.

The [Blood library](./library.md) declares no capabilities, so the compiler refuses it any access to files, the network, the clock or the environment.

## Input limits

- The body is at most `MAX_BARS × 512 + 1048576` bytes, checked before parsing (413).
- At most `MAX_BARS` bars (default 5000).
- `symbol` up to 128 characters, `timeframe` up to 32.
- Every bar is checked: positive finite prices, consistent high and low, finite non-negative volume, strictly increasing times, no extra fields.
- Every indicator parameter is checked for name, type and range.
- At most 10000 open connections per worker, request headers up to 16384 bytes and 100 lines.

A request that passes these checks can still be expensive: SMC outputs walk the full history, and raising `MAX_BARS` raises the cost of one request. Rate-limit in the proxy if clients are untrusted. The command-line tool applies the parameter and bar checks but not `MAX_BARS`.

## Errors do not leak internals

A failure inside an indicator returns 500 with the fixed body `{"detail": "indicator computation failed"}`. A request the server cannot answer at all gets 500 with the fixed text `Internal Server Error`. Over MCP a failed computation returns the same one-line exception text wickworks returns, such as `cannot convert input 100000000000000000000 with the unit 's'`: it can repeat a value from the request, but never a file path, a stack trace or anything from the server's environment.

## The container

The image is a distroless Debian base with one binary, no shell and no package manager. It runs as the unprivileged user 65532 and needs no capabilities, volumes or mounts for the server. The repository's Compose file also runs it with a read-only root filesystem, all capabilities dropped and `no-new-privileges`. Base images are pinned by digest and the Blood toolchain by checksum in the [Dockerfile](https://github.com/psyb0t/blood-wicks/blob/main/Dockerfile). Published images are scanned in CI and the findings go to the repository's Security tab.

## Reporting a vulnerability

See [SECURITY.md](https://github.com/psyb0t/blood-wicks/blob/main/SECURITY.md).
