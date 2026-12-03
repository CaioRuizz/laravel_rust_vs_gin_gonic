# Ponto de entrada único do benchmark. Tudo roda em Docker; nada é instalado no Mac.
SHELL := /bin/bash
.DEFAULT_GOAL := help

RUST_IMG := lrbench/rust-ferramentas:1.99.1
GO_IMG   := golang:1.27.3-trixie
PY_IMG   := python:3.13.18-slim-trixie
COMPOSE  := docker compose
SERVIDORES := laravel-rust gin-pgx gin-gorm

RUST_RUN := docker run --rm --label lrbench.projeto=1 \
	-v lrbench-cargo-registry:/usr/local/cargo/registry \
	-v lrbench-cargo-target:/app/target \
	-v "$(CURDIR)/apps/laravel-rust":/app -w /app $(RUST_IMG)
GO_RUN := docker run --rm --label lrbench.projeto=1 \
	-v lrbench-go-mod-vol:/go/pkg/mod -v lrbench-go-build-vol:/root/.cache/go-build \
	-v "$(CURDIR)/apps/gin":/src -w /src $(GO_IMG)

.PHONY: help setup lint test test-unidade test-equivalencia up down smoke bench relatorio limpar vm-preparar vm-sincronizar vm-bench vm-resultados

help: ## Lista os alvos
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup: ## Constrói as imagens dos servidores, do gerador de carga e de ferramentas
	$(COMPOSE) --profile carga build
	docker build -q --label lrbench.projeto=1 -t $(RUST_IMG) -f apps/laravel-rust/ferramentas.Dockerfile apps/laravel-rust

lint: ## Formatação e análise estática (Go e Rust)
	$(GO_RUN) sh -c 'test -z "$$(gofmt -l .)" || { gofmt -l .; exit 1; }; go vet ./...'
	$(RUST_RUN) sh -c 'cargo fmt --check && cargo clippy --locked --release -- -D warnings'

test: test-unidade test-equivalencia ## Todos os testes

test-unidade: ## Testes unitários das implementações e do orquestrador (sem banco)
	$(GO_RUN) go test ./...
	$(RUST_RUN) cargo test --locked --release
	docker run --rm --label lrbench.projeto=1 -v "$(CURDIR)/bench":/bench:ro -w /bench $(PY_IMG) \
		python -m unittest -v test_executar test_relatorio

test-equivalencia: up ## Mesmas requisições aos três servidores, conferindo o contrato
	docker run --rm --label lrbench.projeto=1 --network lrbench_default \
		-v "$(CURDIR)/tests/equivalencia":/testes:ro $(PY_IMG) \
		python -I -m unittest discover -s /testes -v

up: ## Sobe o Postgres e os três servidores
	$(COMPOSE) up -d --build --wait postgres $(SERVIDORES)

down: ## Para o ambiente (mantém volumes de cache)
	$(COMPOSE) --profile carga down --remove-orphans

smoke: up ## Confere que os três servidores respondem igual em /api/json
	@for p in 18001 18002 18003; do \
		printf '%s ' "$$p"; curl -fsS "http://127.0.0.1:$$p/api/json"; echo; \
	done | tee /dev/stderr | cut -d' ' -f2- | sort -u | wc -l | tr -d ' ' | grep -qx 1 \
		&& echo "smoke: respostas idênticas" || { echo "smoke: respostas diferentes"; exit 1; }

PERFIL ?= rapido
bench: ## Rodada de carga (PERFIL=rapido|completo; CARGAS=json,cpu… opcional)
	python3 bench/executar.py --perfil $(PERFIL) $(if $(CARGAS),--cargas $(CARGAS))

# --- VM de benchmark (ADR 0006). Ligar e desligar a VM é pelo MCP do Umbrel, fora do Makefile.
VM_SSH ?= $(HOME)/.config/lrbench/ssh.sh
VM_DIR := lrbench

vm-preparar: ## Instala Docker e afins na VM (idempotente)
	$(VM_SSH) 'bash -s' < infra/vm/preparar-vm.sh

vm-sincronizar: ## Copia o código (arquivos do git, sem os ignorados) para a VM
	$(VM_SSH) -n '! pgrep -f "[p]ython3 bench/executar.py" >/dev/null || { echo "rodada em andamento na VM; não sincronizo" >&2; exit 1; }'
	$(VM_SSH) -n 'mkdir -p $(VM_DIR) && cd $(VM_DIR) && find . -mindepth 1 -maxdepth 1 ! -name resultados ! -name .tmp -exec rm -rf {} +'
	git ls-files -co --exclude-standard -z | COPYFILE_DISABLE=1 xargs -0 tar -czf - | $(VM_SSH) 'tar -xzf - -C $(VM_DIR)'

vm-bench: vm-sincronizar ## Dispara a rodada na VM, desacoplada do SSH (PERFIL=rapido|completo)
	$(VM_SSH) -n 'cd $(VM_DIR) && infra/vm/disparar.sh $(PERFIL) "$(CARGAS)" $(shell git rev-parse --short HEAD) $(if $(shell git status --porcelain),1,0)'

vm-resultados: ## Traz da VM os resultados (resultados/) para o Mac
	$(VM_SSH) -n 'cd $(VM_DIR) && tar -czf - resultados' | tar -xzf -

relatorio: ## Gera docs/relatorio.md e os gráficos a partir da rodada completa mais recente
	python3 bench/relatorio.py $(RESUMO)

limpar: ## Remove containers, imagens e volumes do projeto (só os do projeto)
	$(COMPOSE) --profile carga down --remove-orphans --volumes --rmi local
	-docker rm -f $$(docker ps -aq --filter label=lrbench.projeto=1) 2>/dev/null
	-docker image rm $$(docker images -q --filter label=lrbench.projeto=1) 2>/dev/null
	-docker volume rm lrbench-cargo-registry lrbench-cargo-target lrbench-go-mod-vol lrbench-go-build-vol 2>/dev/null
	@echo "O cache de build do BuildKit (ids lrbench-*) não é apagado aqui: 'docker builder prune' é global."
