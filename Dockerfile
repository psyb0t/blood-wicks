# syntax=docker/dockerfile:1.7
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979 AS builder

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates clang curl git libc6-dev \
 && rm -rf /var/lib/apt/lists/*

ARG TARGETARCH
RUN set -eu; \
    case "$TARGETARCH" in \
        amd64) arch=x86_64; sum=6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b ;; \
        arm64) arch=arm64; sum=657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce ;; \
        *) echo "unsupported architecture $TARGETARCH" >&2; exit 1 ;; \
    esac; \
    archive="blood-0.0.28-linux-$arch.tar.gz"; \
    cd /tmp; \
    curl -fsSL "https://github.com/anomalyco/blood/releases/download/v0.0.28/$archive" -o "$archive"; \
    printf '%s  %s\n' "$sum" "$archive" | sha256sum --check; \
    mkdir -p /opt/blood; \
    tar -xzf "$archive" -C /opt/blood --no-same-owner; \
    rm "$archive"

# A published image must run on any CPU of its architecture, so no -march=native.
ENV PATH="/opt/blood:${PATH}" BLOOD_PKG_CACHE=/opt/blood-pkgs BLOOD_CPU=generic

WORKDIR /src
COPY workspace.blood package.lock ./
COPY wicks/package.blood wicks/
COPY cli/package.blood cli/
RUN blood pkg fetch

COPY wicks/src wicks/src
COPY cli/*.blood cli/
RUN mkdir -p /out && blood --frozen build wicks_cli.main --release -o /out/wicks

# -----------------------------------------------------------------------------
# The binary links only glibc, which this image carries; it has no shell and no package manager.
FROM gcr.io/distroless/base-debian13:nonroot@sha256:90ec1ffea069bc956aefca8e868eaf22db7126950e25fc63913c07a5c518ec75 AS runtime

# Must equal server.json's `name`: the MCP Registry checks it to tie the entry to this image.
LABEL io.modelcontextprotocol.server.name="io.github.psyb0t/blood-wicks"

ENV TZ=UTC \
    HOST=0.0.0.0 \
    PORT=8000 \
    LOG_LEVEL=INFO \
    MAX_BARS=5000 \
    MIN_BARS=50

COPY --from=builder --chown=0:0 --chmod=0555 /out/wicks /usr/local/bin/wicks
COPY --chown=0:0 --chmod=0444 LICENSE THIRD_PARTY.md /usr/share/doc/blood-wicks/
COPY --chown=0:0 --chmod=0444 LICENSES /usr/share/doc/blood-wicks/LICENSES/

USER 65532:65532
WORKDIR /data
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=30s --retries=5 \
    CMD ["/usr/local/bin/wicks", "healthcheck"]

ENTRYPOINT ["/usr/local/bin/wicks"]
CMD ["serve"]
