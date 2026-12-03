# syntax=docker/dockerfile:1.7
FROM rust:1.99.1-slim-trixie AS build
# O jemalloc do oha compila com autotools e precisa do make.
RUN apt-get update && apt-get install -y --no-install-recommends make \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=cache,id=lrbench-cargo-registry,target=/usr/local/cargo/registry \
    cargo install oha --version 1.16.0 --locked --root /out

FROM debian:trixie-20261104-slim
COPY --from=build /out/bin/oha /usr/local/bin/oha
ENTRYPOINT ["oha"]
