# syntax=docker/dockerfile:1.7
FROM rust:1.99.1-slim-trixie AS build
WORKDIR /app
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN --mount=type=cache,id=lrbench-cargo-registry,target=/usr/local/cargo/registry \
    --mount=type=cache,id=lrbench-cargo-target,target=/app/target \
    cargo build --release --locked && cp target/release/bench-laravel-rust /bench-laravel-rust

FROM debian:trixie-20261104-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
# O binário roda a partir da pasta da aplicação, ao lado de public/, resources/views/ e storage/.
WORKDIR /srv/app
COPY public ./public
COPY resources ./resources
COPY storage ./storage
COPY --from=build /bench-laravel-rust ./bench-laravel-rust
RUN useradd --system --no-create-home app && chown -R app storage
USER app
ENV SERVER_HOST=0.0.0.0 SERVER_PORT=8000 APP_ENV=production APP_DEBUG=false LOG_LEVEL=warn \
    APP_URL=http://laravel-rust:8000
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=2s --retries=20 CMD curl -fsS http://127.0.0.1:8000/up || exit 1
CMD ["./bench-laravel-rust"]
