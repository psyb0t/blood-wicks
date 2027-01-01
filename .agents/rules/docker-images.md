# Docker images

- **IMG1** `Dockerfile` builds `psyb0t/blood-wicks` for `linux/amd64` and `linux/arm64` with `BLOOD_CPU=generic`. Never build a published image for the native CPU.
- **IMG2** The Blood toolchain version and checksums are the same in `Dockerfile` and `Dockerfile.dev`.
- **IMG3** Base images are pinned by digest.
- **IMG4** `LABEL io.modelcontextprotocol.server.name` equals `server.json`'s `name`.
- **IMG5** Runtime defaults in the `Dockerfile` `ENV`, `docker-compose.yml`, `cli/serve_config.blood` and `docs/configuration.md` stay equal.
