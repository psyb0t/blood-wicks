---
title: "Install and run"
description: "Run the psyb0t/blood-wicks Docker image with docker run or Docker Compose, pick image tags, check health, or build the wicks binary from source."
---

# Install and run

blood-wicks ships as one Docker image, `psyb0t/blood-wicks`. It holds a single binary, `wicks`, which is both the server and the command-line tool. There is no database and nothing to mount for the server.

## docker run

```bash
docker run --rm -p 127.0.0.1:8000:8000 psyb0t/blood-wicks:latest
```

The default command is `serve`, and the server listens on port 8000. The port binds to loopback because blood-wicks has no authentication; read [Security](./security.md) before you publish it anywhere else. Check that it is up:

```bash
curl -s http://localhost:8000/health
```

Pass [configuration](./configuration.md) as environment variables:

```bash
docker run --rm \
  -p 127.0.0.1:8000:8000 \
  -e MAX_BARS=20000 \
  -e WORKERS=4 \
  psyb0t/blood-wicks:latest
```

## Command line in the image

Any other command replaces `serve`. `-i` keeps stdin open so you can pipe a file in:

```bash
docker run --rm -i psyb0t/blood-wicks compute - \
  --indicators '{"rsi":true}' < bars.csv
```

The image's working directory is `/data`, so mounting a directory there lets you name files directly:

```bash
docker run --rm -v "$PWD:/data:ro" psyb0t/blood-wicks compute bars.csv \
  --indicators '{"rsi":true}'
```

The process runs as user ID 65532, so the mounted files must be readable by other users. The [command line page](./cli.md) has the full syntax.

## Docker Compose

```yaml
services:
  wicks:
    image: psyb0t/blood-wicks:latest
    init: true
    restart: unless-stopped
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      LOG_LEVEL: INFO
      MAX_BARS: "5000"
      MIN_BARS: "50"
    read_only: true
    cap_drop:
      - ALL
    security_opt:
      - "no-new-privileges:true"
    tmpfs:
      - /tmp:size=64m,noexec,nosuid
    mem_limit: 512m
    cpus: 1.0
    pids_limit: 256
```

The repository's [`docker-compose.yml`](https://github.com/psyb0t/blood-wicks/blob/main/docker-compose.yml) is this service with log rotation and a healthcheck spelled out.

## Image tags and platforms

| Tag | What it is |
| --- | --- |
| `latest` | The newest build of `main` |
| `vX.Y.Z` | A release, the same image that `main` built for the tagged commit |
| `sha-<commit>` | The build of one `main` commit |

The pipeline builds `linux/amd64` and `linux/arm64`. Pin a `vX.Y.Z` tag in production, because `latest` moves with every push to `main`.

## What runs inside

The image is a distroless Debian base with the `wicks` binary and nothing else to run: no shell and no package manager. It is about 26 MB on `linux/amd64`. The process runs as the unprivileged user 65532 with `TZ=UTC`.

A Docker `HEALTHCHECK` runs `wicks healthcheck` every 10 seconds (3 second timeout, 30 second start period, 5 retries), so `docker ps` shows the container as `healthy` once it answers.

## Stopping

On `SIGINT` or `SIGTERM` the server stops accepting connections and gives open ones up to 5 seconds to finish.

## Scaling

Each request is self-contained, so no session affinity is needed. `WORKERS` sets how many threads accept and compute requests in one container, at most one per available CPU. Add replicas behind a load balancer to scale further.

## Upgrades

There is no state, so an upgrade is pulling the new tag and replacing the container:

```bash
docker compose pull
docker compose up -d
```

Read the [changelog](https://github.com/psyb0t/blood-wicks/blob/main/CHANGELOG.md) before moving across a minor version. Before 1.0, a minor release may change the request or response shape, and the changelog says so when it does.

## Build from source

With Docker and Make, `make run` builds the production image from your checkout and starts it on `127.0.0.1:8000` with the same hardening as the Compose file:

```bash
git clone https://github.com/psyb0t/blood-wicks.git
cd blood-wicks
make run
```

`make stop` removes that container. `make build` compiles the binary to `.build/wicks`, built inside the development image for Linux. See [Development](./development.md) for the other targets.
