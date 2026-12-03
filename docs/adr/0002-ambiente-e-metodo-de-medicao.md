# ADR 0002 — Ambiente e método de medição

- Status: aceita
- Data: 02/12/2026

## Contexto

O benchmark roda no Mac do dono (Apple M4, 10 núcleos, 16 GB), em Docker Desktop (VM Linux com
10 CPUs e cerca de 7,6 GB). Gerador de carga, banco e servidor dividem a mesma máquina.

## Alternativas

- Mac em Docker; VM do Umbrel (2 vCPU, pouca folga); Mac gerando carga contra a VM (a rede
  entra na medição). O dono escolheu o Mac em Docker.
- Geradores: `wrk` (sem taxa fixa), `wrk2` (sem manutenção), `k6` (mais pesado por requisição),
  `oha` (Rust, leve, com taxa fixa `-q` e saída JSON).

## Critérios

- Mesmas condições para todos: mesmos limites, mesma rede, mesmo banco, mesmo contrato de API.
- Medir vazão máxima **e** latência sem *coordinated omission*.
- Reprodutível por `make` e com versões fixadas.

## Decisão

**Ambiente**
- Containers com limites fixos: servidor 2 CPUs e 1 GB; Postgres 17 local com 2 CPUs e 1 GB;
  `oha` com 4 CPUs. Sobram 2 CPUs para o Docker e o sistema.
- **Só um servidor de pé por vez** durante a medição.
- Postgres local, não o do NAS: o do NAS é compartilhado e a rede entraria na medição.
- O esquema é um só (`db/init.sql`), criado pelo Postgres; nenhum servidor roda migrações.
- Pool de conexões igual nos três (`DB_MAX_CONNECTIONS`, a variável que o Laravel Rust já lê).
- Sem log de acesso por requisição em nenhum servidor (Laravel com `LOG_LEVEL=warn`; Gin com
  `gin.New()` + `Recovery`). Cada um usa a pilha de middleware padrão do seu grupo de API.
- Laravel Rust em modo de produção (`APP_ENV=production`), com a proteção padrão de *Host*:
  os hosts do benchmark (`laravel-rust`, `127.0.0.1`, `localhost`) entram em `trust_hosts`. Os
  cabeçalhos de segurança que o Laravel acrescenta por padrão (`X-Frame-Options`,
  `X-Content-Type-Options`) ficam ligados; o Gin não os acrescenta. Os dois fazem parte do
  padrão de cada framework e são mantidos.
- Go respeita o limite de CPU do container (`GOMAXPROCS` ciente de cgroup desde o Go 1.25); o
  Tokio usa `available_parallelism`, que também respeita o cgroup.

**Método (por carga e por servidor)**
1. Aquecimento de 30 s, descartado.
2. Vazão máxima: 3 rodadas de 60 s com concorrência fixa; relatamos a mediana e a dispersão.
3. Latência: 1 rodada de 60 s a uma taxa fixa (`oha -q`) de cerca de 50% da menor vazão máxima
   entre os concorrentes, igual para todos; relatamos p50, p99 e p99,9 e a taxa de erro.
4. Memória RSS amostrada por `docker stats` durante a rodada; tamanho da imagem anotado.
5. Ordem dos servidores alternada entre rodadas, para não favorecer quem roda primeiro.

## Consequências

- Os números servem para comparar os concorrentes entre si, **não** como valor absoluto: o
  gerador divide a máquina com o servidor, e o Docker Desktop no macOS acrescenta uma VM.
- O relatório traz a tabela de hardware e versões e essa limitação em destaque.
