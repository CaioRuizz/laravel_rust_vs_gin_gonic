# ADR 0006 — VM de benchmark como ambiente de referência

- Status: aceita
- Data: 03/12/2026
- Substitui a parte "Ambiente" da ADR 0002 (o método continua o mesmo, ADRs 0002 e 0005).

## Contexto

A ADR 0002 escolheu o Mac do dono, em Docker Desktop, para as medições. Na prática o dono usa o
Mac ao mesmo tempo, e isso vira ruído: na rodada rápida, três medições travaram por cerca de
1 s (`docs/validacao-do-metodo.md`). O dono criou no Umbrel uma VM só para benchmarks e pediu
que ela seja a referência das medições daqui em diante.

## Alternativas

1. Continuar no Mac, rodando à noite.
2. VM `Benchmarks` com os recursos com que foi criada: 2 vCPU, 4 GB e 20 GB. Gerador, banco e
   servidor dividiriam 2 vCPU, e o gerador tiraria mais CPU justamente do servidor mais rápido.
3. VM `Benchmarks` com 8 vCPU, 8 GB e 40 GB, cada peça em núcleos próprios.

## Critérios

- Máquina dedicada, sem uso interativo durante a medição.
- Gerador, banco e servidor sem disputar os mesmos núcleos.
- Não esquentar demais o Umbrel: carga contínua em muitos núcleos já desligou o aparelho por
  superaquecimento (84 °C, em 15/11/2026).

## Decisão

Alternativa 3, escolhida pelo dono.

- **Máquina:** VM `Benchmarks` (`ubuntu-server-2`) no Umbrel, Ubuntu 26.04, amd64, KVM, 8 vCPU,
  8 GB e 40 GB. Docker 29.1.3, Compose 2.40.3 e Buildx 0.30.1 dos pacotes do Ubuntu, com versão
  fixada (`infra/vm/preparar-vm.sh`). Os serviços que acordam sozinhos (apt, man-db, motd)
  ficam desligados.
- **Núcleos fixados** (`compose.vm.yaml`, `cpuset`), além do limite de cota:
  - servidor medido: núcleos 0 e 1;
  - Postgres: núcleos 2 e 3;
  - gerador (`oha`, 3 threads): núcleos 4 a 6;
  - núcleo 7: sistema, Docker e o próprio orquestrador.
- **Tudo roda dentro da VM**, inclusive o gerador; nenhuma rede física fica no caminho medido.
- **Pausa de 60 s entre cargas**, com os servidores parados, para o Umbrel esfriar. A temperatura
  do Umbrel é conferida antes e depois de cada rodada.
- **A VM fica desligada fora das rodadas**, por pedido do dono. É ligada e desligada pelo MCP do
  Umbrel.
- **Operação:** `make vm-preparar` (uma vez), `make vm-bench PERFIL=…` (copia o código e
  dispara a rodada desacoplada do SSH, com teto de 5 h) e `make vm-resultados` (traz os
  resultados).

## Consequências

- Os números deixam de ser comparáveis com os da rodada no Mac (outra CPU, outra arquitetura).
  Os do Mac serviram só para validar o método e não são publicados.
- Os apps do Umbrel continuam rodando ao lado (Airflow, Gitea Runner etc.) e são uma fonte de
  ruído que não controlamos. O relatório registra a carga do Umbrel no início e no fim de cada
  rodada, e as rodadas de taxa fixa abaixo da taxa continuam sendo descartadas e repetidas
  (ADR 0005).
- A VM é amd64, e o Mac é arm64: as imagens são construídas na própria VM.
