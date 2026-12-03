# syntax=docker/dockerfile:1.7
FROM golang:1.27.3-trixie AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN --mount=type=cache,id=lrbench-go-mod,target=/go/pkg/mod go mod download
COPY *.go ./
RUN --mount=type=cache,id=lrbench-go-mod,target=/go/pkg/mod \
    --mount=type=cache,id=lrbench-go-build,target=/root/.cache/go-build \
    CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /bench-gin .

FROM debian:trixie-20261104-slim
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /bench-gin /usr/local/bin/bench-gin
RUN useradd --system --no-create-home app
USER app
ENV SERVER_PORT=8000 GIN_MODE=release
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=2s --retries=20 CMD curl -fsS http://127.0.0.1:8000/up || exit 1
CMD ["bench-gin"]
