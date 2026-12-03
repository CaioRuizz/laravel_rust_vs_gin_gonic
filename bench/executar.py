#!/usr/bin/env python3
"""Orquestra o benchmark (ADRs 0002 e 0005). Só biblioteca padrão; comanda o Docker do Mac.

Para cada carga:
  Passo A (vazão máxima): para cada servidor, sobe só ele (banco zerado quando a carga usa o
    banco), aquece e mede N rodadas com concorrência fixa.
  Passo B (latência): taxa fixa = FRACAO_TAXA × menor vazão máxima entre os servidores; mede de
    novo cada servidor nessa taxa, N rodadas válidas, com correção de *coordinated omission*.
    Rodada que não atinge a taxa é descartada e repetida.
Durante cada medição, amostra CPU e memória do servidor, do gerador e do banco (docker stats).

Uso: python3 bench/executar.py --perfil rapido|completo [--cargas json,cpu] [--servidores ...]
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import random
import re
import statistics
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
REDE = "lrbench_default"
IMAGEM_OHA = "lrbench/oha:1.16.0"
SERVIDORES = ["laravel-rust", "gin-pgx", "gin-gorm"]
CONTAINER_BANCO = "lrbench-postgres-1"
SEGREDO_JWT = b"benchmark-segredo-publico-nao-usar-em-producao"
LINHAS_ENTRADA = 20_000
FRACAO_TAXA = 0.5
# Rodada de taxa fixa que não atinge esta fração da taxa pedida é descartada e repetida (ADR 0005).
MINIMO_TAXA_ATINGIDA = 0.98
REPETICOES_EXTRAS = 2

PERFIS = {
    # Rodada curta, para validar o método (fase 2).
    "rapido": dict(aquecimento=5, rodadas=1, duracao=10, aquecimento_taxa=5, duracao_taxa=10),
    # Rodada do relatório (fase 3).
    "completo": dict(aquecimento=30, rodadas=3, duracao=60, aquecimento_taxa=15, duracao_taxa=60),
}
CONCORRENCIA_MAXIMA = 64
CONCORRENCIA_TAXA = 256
# Na VM, o gerador fica em núcleos próprios (compose.vm.yaml e ADR 0006).
CPUS_OHA = int(os.environ.get("LRBENCH_CPUS_OHA", "4"))
CPUSET_OHA = os.environ.get("LRBENCH_CPUSET_OHA", "")
# O oha guarda o resultado de cada requisição até o fim da rodada: ~60 mil req/s por 60 s passa
# de 1 GB (o Gin foi morto por falta de memória com 1 GB na VM). Cabe ao lado do servidor (1 GB)
# e do Postgres (1 GB) nos 8 GB da VM.
MEMORIA_OHA = "4g"
# Pausa entre cargas, para o Umbrel esfriar (Pegadinhas: calor com carga contínua).
PAUSA_ENTRE_CARGAS = int(os.environ.get("LRBENCH_PAUSA", "0"))
LABEL = "lrbench.projeto=1"


@dataclass
class Carga:
    nome: str
    descricao: str
    metodo: str = "GET"
    caminho: str | None = None  # rota fixa; senão, arquivo de URLs
    urls: str | None = None  # nome do arquivo de URLs (um por servidor)
    corpos: str | None = None  # nome do arquivo de corpos (uma linha por requisição)
    autenticada: bool = False
    usa_banco: bool = False
    status_esperado: int = 200


CARGAS = [
    Carga("json", "JSON simples", caminho="/api/json"),
    Carga("cpu", "CPU pesada", caminho="/api/cpu"),
    Carga("crud-ler", "CRUD: buscar por id", urls="ler", usa_banco=True),
    Carga("crud-listar", "CRUD: listar por categoria", urls="listar", usa_banco=True),
    Carga("crud-criar", "CRUD: criar", metodo="POST", caminho="/api/itens", corpos="criar",
          usa_banco=True, status_esperado=201),
    Carga("crud-atualizar", "CRUD: atualizar", metodo="PUT", urls="atualizar", corpos="atualizar",
          usa_banco=True),
    Carga("pedidos", "Validação + auth", metodo="POST", caminho="/api/pedidos", corpos="pedidos",
          autenticada=True, status_esperado=201),
]


def log(mensagem: str) -> None:
    agora = dt.datetime.now().strftime("%H:%M:%S")
    print(f"[{agora}] {mensagem}", flush=True)


def rodar(*comando: str, capturar: bool = False, checar: bool = True) -> str:
    resultado = subprocess.run(comando, cwd=RAIZ, text=True, capture_output=True)
    if checar and resultado.returncode != 0:
        raise RuntimeError(f"falhou: {' '.join(comando)}\n{resultado.stderr[-2000:]}")
    return resultado.stdout if capturar else ""


# --- Entradas ------------------------------------------------------------------------------


def _b64(dados: bytes) -> str:
    return base64.urlsafe_b64encode(dados).rstrip(b"=").decode()


def token_jwt() -> str:
    cabecalho = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    corpo = _b64(json.dumps({"sub": "bench", "exp": 4102444800}).encode())
    assinatura = hmac.new(SEGREDO_JWT, f"{cabecalho}.{corpo}".encode(), hashlib.sha256).digest()
    return f"{cabecalho}.{corpo}.{_b64(assinatura)}"


def gerar_entradas(pasta: Path, servidores: list[str], semente: int) -> None:
    """URLs e corpos aleatórios, mas reprodutíveis (semente fixa) e iguais para todos."""
    pasta.mkdir(parents=True, exist_ok=True)
    aleatorio = random.Random(semente)

    ids_ler = [aleatorio.randint(1, 100_000) for _ in range(LINHAS_ENTRADA)]
    ids_atualizar = [aleatorio.randint(1, 100_000) for _ in range(LINHAS_ENTRADA)]
    categorias = [f"cat-{aleatorio.randint(0, 19):02d}" for _ in range(LINHAS_ENTRADA)]
    for servidor in servidores:
        base = f"http://{servidor}:8000"
        (pasta / f"urls-ler-{servidor}.txt").write_text("".join(f"{base}/api/itens/{i}\n" for i in ids_ler))
        (pasta / f"urls-atualizar-{servidor}.txt").write_text(
            "".join(f"{base}/api/itens/{i}\n" for i in ids_atualizar))
        (pasta / f"urls-listar-{servidor}.txt").write_text(
            "".join(f"{base}/api/itens?categoria={c}&limite=20\n" for c in categorias))

    def item() -> str:
        # Valores aleatórios num espaço grande: um PUT quase nunca repete o valor da linha, então
        # o Laravel Rust não pode pular o UPDATE por "nada mudou" (ADR 0005).
        return json.dumps({
            "nome": f"bench-{aleatorio.getrandbits(48):012x}",
            "categoria": f"cat-{aleatorio.randint(0, 19):02d}",
            "preco_centavos": aleatorio.randint(0, 10_000_000),
            "estoque": aleatorio.randint(0, 1_000_000_000),
        }, separators=(",", ":"))

    (pasta / "corpos-criar.txt").write_text("".join(item() + "\n" for _ in range(LINHAS_ENTRADA)))
    (pasta / "corpos-atualizar.txt").write_text("".join(item() + "\n" for _ in range(LINHAS_ENTRADA)))

    def pedido() -> str:
        linhas = [{"item_id": aleatorio.randint(1, 100_000), "quantidade": aleatorio.randint(1, 100)}
                  for _ in range(aleatorio.randint(1, 10))]
        return json.dumps({"cliente_email": f"cliente{aleatorio.randint(1, 10**6)}@exemplo.com",
                           "itens": linhas, "observacao": "entregar na portaria"}, separators=(",", ":"))

    (pasta / "corpos-pedidos.txt").write_text("".join(pedido() + "\n" for _ in range(LINHAS_ENTRADA)))


# --- Ambiente ------------------------------------------------------------------------------


def preparar(servidor: str, zerar_banco: bool) -> None:
    """Deixa de pé só o servidor medido (recriado, memória limpa) e o Postgres."""
    rodar("docker", "compose", "stop", *SERVIDORES)
    if zerar_banco:
        rodar("docker", "compose", "rm", "-sfv", "postgres")
    rodar("docker", "compose", "up", "-d", "--wait", "postgres")
    rodar("docker", "compose", "up", "-d", "--force-recreate", "--no-deps", "--wait", servidor)
    time.sleep(2)


def container_de(servidor: str) -> str:
    return f"lrbench-{servidor}-1"


class Amostrador:
    """Amostra CPU e memória de containers com `docker stats --no-stream` em laço."""

    def __init__(self, containers: list[str]):
        self.containers = containers
        self.amostras: dict[str, list[tuple[float, float]]] = {c: [] for c in containers}
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._laco, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._parar.set()
        self._thread.join(timeout=10)

    def _laco(self) -> None:
        while not self._parar.is_set():
            saida = subprocess.run(
                ["docker", "stats", "--no-stream", "--format", "{{json .}}", *self.containers],
                text=True, capture_output=True).stdout
            for linha in saida.splitlines():
                try:
                    dados = json.loads(linha)
                except json.JSONDecodeError:
                    continue
                nome = dados.get("Name")
                if nome in self.amostras:
                    self.amostras[nome].append((cpu_percentual(dados["CPUPerc"]), memoria_mib(dados["MemUsage"])))

    def resumo(self, container: str) -> dict:
        amostras = self.amostras.get(container) or []
        if not amostras:
            return {"amostras": 0}
        cpus = [c for c, _ in amostras]
        memorias = [m for _, m in amostras]
        return {
            "amostras": len(amostras),
            "cpu_media_pct": round(statistics.mean(cpus), 1),
            "cpu_max_pct": round(max(cpus), 1),
            "mem_media_mib": round(statistics.mean(memorias), 1),
            "mem_max_mib": round(max(memorias), 1),
        }


def cpu_percentual(texto: str) -> float:
    return float(texto.rstrip("%") or 0)


UNIDADES = {"B": 1 / 2**20, "KiB": 1 / 1024, "MiB": 1, "GiB": 1024, "kB": 1000 / 2**20, "MB": 10**6 / 2**20,
            "GB": 10**9 / 2**20}


def memoria_mib(texto: str) -> float:
    usado = texto.split("/")[0].strip()
    numero, unidade = re.fullmatch(r"([\d.]+)\s*([A-Za-z]+)", usado).groups()
    return float(numero) * UNIDADES[unidade]


def memoria_ociosa(servidor: str) -> float:
    saida = rodar("docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", container_de(servidor), capturar=True)
    return round(memoria_mib(saida.strip()), 1)


# --- Medição -------------------------------------------------------------------------------


def argumentos_oha(carga: Carga, servidor: str, token: str) -> list[str]:
    args = ["-m", carga.metodo, "-t", "30s"]
    if carga.corpos:
        args += ["-T", "application/json", "-Z", f"/entrada/corpos-{carga.corpos}.txt"]
    if carga.autenticada:
        args += ["-H", f"Authorization: Bearer {token}"]
    args += ["-H", "Accept: application/json"]
    if carga.urls:
        args += ["--urls-from-file", f"/entrada/urls-{carga.urls}-{servidor}.txt"]
    else:
        args += [f"http://{servidor}:8000{carga.caminho}"]
    return args


def medir(carga: Carga, servidor: str, duracao: int, concorrencia: int, saida: Path, entrada: Path,
          token: str, taxa: float | None = None) -> dict:
    """Roda o oha num container próprio e devolve o JSON dele com as amostras de recursos."""
    nome = f"lrbench-oha-{int(time.time() * 1000)}"
    extra = ["-q", f"{taxa:.0f}", "--latency-correction"] if taxa else []
    comando = [
        "docker", "run", "-d", "--name", nome, "--label", LABEL, "--cpus", str(CPUS_OHA), *(["--cpuset-cpus", CPUSET_OHA] if CPUSET_OHA else []), "--memory", MEMORIA_OHA,
        "--network", REDE, "-v", f"{entrada}:/entrada:ro", "-v", f"{saida.parent}:/saida",
        IMAGEM_OHA, "--no-tui", "--worker-threads", str(CPUS_OHA), "-z", f"{duracao}s", "-c", str(concorrencia),
        *extra, "--output-format", "json", "-o", f"/saida/{saida.name}",
        *argumentos_oha(carga, servidor, token),
    ]
    inicio = time.strftime("%H:%M:%S")
    rodar(*comando)
    try:
        with Amostrador([container_de(servidor), nome, CONTAINER_BANCO]) as amostrador:
            codigo = rodar("docker", "wait", nome, capturar=True).strip()
        if codigo != "0":
            logs = rodar("docker", "logs", nome, capturar=True, checar=False)
            raise RuntimeError(f"oha saiu com {codigo}: {logs[-1000:]}")
    finally:
        rodar("docker", "rm", "-f", nome, checar=False)

    dados = json.loads(saida.read_text())
    return {
        "oha": dados,
        "servidor_recursos": amostrador.resumo(container_de(servidor)),
        "gerador_recursos": amostrador.resumo(nome),
        "banco_recursos": amostrador.resumo(CONTAINER_BANCO),
        "inicio_local": inicio,
    }


def resumir_medicao(medicao: dict, carga: Carga) -> dict:
    oha = medicao["oha"]
    status = {int(k): v for k, v in oha["statusCodeDistribution"].items()}
    erros = {k: v for k, v in oha["errorDistribution"].items() if k != "aborted due to deadline"}
    esperadas = status.get(carga.status_esperado, 0)
    total = sum(status.values()) + sum(erros.values())
    pct = oha["latencyPercentiles"]
    return {
        "rps": round(oha["summary"]["requestsPerSec"], 1),
        "respostas_esperadas": esperadas,
        "falhas": total - esperadas,
        "status": status,
        "erros": erros,
        "latencia_ms": {k: round((v or 0) * 1000, 3) for k, v in pct.items()},
        "servidor": medicao["servidor_recursos"],
        "gerador": medicao["gerador_recursos"],
        "banco": medicao["banco_recursos"],
        "inicio_local": medicao["inicio_local"],
    }


def passo_maximo(carga: Carga, servidor: str, perfil: dict, pasta: Path, entrada: Path, token: str) -> dict:
    preparar(servidor, zerar_banco=carga.usa_banco)
    ociosa = memoria_ociosa(servidor)
    log(f"  {servidor}: aquecendo {perfil['aquecimento']} s")
    medir(carga, servidor, perfil["aquecimento"], CONCORRENCIA_MAXIMA, pasta / f"{carga.nome}-{servidor}-aquecimento.json",
          entrada, token)

    rodadas = []
    for rodada in range(1, perfil["rodadas"] + 1):
        medicao = medir(carga, servidor, perfil["duracao"], CONCORRENCIA_MAXIMA,
                        pasta / f"{carga.nome}-{servidor}-maximo-{rodada}.json", entrada, token)
        resumo = resumir_medicao(medicao, carga)
        rodadas.append(resumo)
        log(f"  {servidor}: rodada {rodada}: {resumo['rps']:.0f} req/s, p99 {resumo['latencia_ms']['p99']} ms, "
            f"falhas {resumo['falhas']}, CPU servidor {resumo['servidor'].get('cpu_media_pct')}%, "
            f"CPU gerador {resumo['gerador'].get('cpu_media_pct')}%, CPU banco {resumo['banco'].get('cpu_media_pct')}%")

    rps = [r["rps"] for r in rodadas]
    mediana = sorted(rodadas, key=lambda r: r["rps"])[len(rodadas) // 2]
    return {"mem_ociosa_mib": ociosa, "rps_mediana": statistics.median(rps), "rps_min": min(rps), "rps_max": max(rps),
            "rodada_mediana": mediana, "rodadas": rodadas}


def passo_taxa(carga: Carga, servidor: str, taxa: float, perfil: dict, pasta: Path, entrada: Path, token: str) -> dict:
    """Mede N rodadas válidas na taxa fixa; rodada abaixo da taxa é descartada e repetida."""
    preparar(servidor, zerar_banco=carga.usa_banco)
    medir(carga, servidor, perfil["aquecimento_taxa"], CONCORRENCIA_TAXA,
          pasta / f"{carga.nome}-{servidor}-taxa-aquecimento.json", entrada, token, taxa=taxa)

    validas, descartadas = [], []
    tentativa = 0
    while len(validas) < perfil["rodadas"] and len(descartadas) <= REPETICOES_EXTRAS:
        tentativa += 1
        medicao = medir(carga, servidor, perfil["duracao_taxa"], CONCORRENCIA_TAXA,
                        pasta / f"{carga.nome}-{servidor}-taxa-{tentativa}.json", entrada, token, taxa=taxa)
        resumo = resumir_medicao(medicao, carga)
        valida = rodada_de_taxa_valida(resumo, taxa)
        (validas if valida else descartadas).append(resumo)
        log(f"  {servidor}: taxa {taxa:.0f} req/s, tentativa {tentativa}: obtido {resumo['rps']:.0f}, "
            f"p50 {resumo['latencia_ms']['p50']} ms, p99 {resumo['latencia_ms']['p99']} ms, "
            f"p99.9 {resumo['latencia_ms']['p99.9']} ms, falhas {resumo['falhas']}"
            + ("" if valida else " -> DESCARTADA (abaixo da taxa ou com falhas)"))

    return {"rodadas": validas, "descartadas": descartadas, "latencia_ms": mediana_das_latencias(validas),
            "completa": len(validas) == perfil["rodadas"]}


def rodada_de_taxa_valida(resumo: dict, taxa: float) -> bool:
    return resumo["falhas"] == 0 and resumo["rps"] >= MINIMO_TAXA_ATINGIDA * taxa


def mediana_das_latencias(rodadas: list[dict]) -> dict:
    """Mediana, entre as rodadas, de cada percentil de latência."""
    if not rodadas:
        return {}
    return {chave: statistics.median(r["latencia_ms"][chave] for r in rodadas) for chave in rodadas[0]["latencia_ms"]}


# --- Execução ------------------------------------------------------------------------------


def nome_da_maquina() -> str:
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for linha in cpuinfo.read_text().splitlines():
            if linha.startswith("model name"):
                return linha.split(":", 1)[1].strip()
    return rodar("sysctl", "-n", "machdep.cpu.brand_string", capturar=True, checar=False).strip()


def metadados(perfil_nome: str) -> dict:
    info = json.loads(rodar("docker", "info", "--format", "{{json .}}", capturar=True))
    imagens = {}
    for imagem in ("lrbench/laravel-rust:dev", "lrbench/gin:dev", IMAGEM_OHA):
        tamanho = rodar("docker", "image", "inspect", "--format", "{{.Size}}", imagem, capturar=True).strip()
        imagens[imagem] = round(int(tamanho) / 2**20, 1)
    return {
        "inicio": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "perfil": perfil_nome,
        "parametros": {**PERFIS[perfil_nome], "concorrencia_maxima": CONCORRENCIA_MAXIMA,
                       "concorrencia_taxa": CONCORRENCIA_TAXA, "fracao_taxa": FRACAO_TAXA, "cpus_oha": CPUS_OHA,
                       "minimo_taxa_atingida": MINIMO_TAXA_ATINGIDA, "repeticoes_extras": REPETICOES_EXTRAS},
        "git": os.environ.get("LRBENCH_GIT") or rodar("git", "rev-parse", "--short", "HEAD", capturar=True, checar=False).strip(),
        "git_sujo": os.environ.get("LRBENCH_GIT_SUJO") == "1",
        "maquina": nome_da_maquina(),
        "ambiente": os.environ.get("LRBENCH_AMBIENTE", "local"),
        "compose": os.environ.get("COMPOSE_FILE", "compose.yaml"),
        "cpuset_oha": CPUSET_OHA,
        "docker": {"versao": info.get("ServerVersion"), "cpus": info.get("NCPU"),
                   "memoria_gib": round(info.get("MemTotal", 0) / 2**30, 1), "kernel": info.get("KernelVersion")},
        "imagens_mib": imagens,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--perfil", choices=PERFIS, default="rapido")
    parser.add_argument("--cargas", default=",".join(c.nome for c in CARGAS))
    parser.add_argument("--servidores", default=",".join(SERVIDORES))
    parser.add_argument("--semente", type=int, default=20261202)
    args = parser.parse_args()

    perfil = PERFIS[args.perfil]
    cargas = [c for c in CARGAS if c.nome in args.cargas.split(",")]
    servidores = [s for s in SERVIDORES if s in args.servidores.split(",")]

    execucao = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{args.perfil}"
    pasta = RAIZ / "resultados" / execucao
    brutos = pasta / "brutos"
    entrada = RAIZ / ".tmp" / "entrada"
    brutos.mkdir(parents=True)
    gerar_entradas(entrada, servidores, args.semente)
    token = token_jwt()

    log(f"execução {execucao}: cargas {[c.nome for c in cargas]}, servidores {servidores}")
    rodar("docker", "compose", "--profile", "carga", "build", "-q")
    resultado = {"metadados": metadados(args.perfil), "cargas": {}}

    for indice, carga in enumerate(cargas):
        # A ordem dos servidores gira de carga para carga, para ninguém ser sempre o primeiro.
        ordem = servidores[indice % len(servidores):] + servidores[:indice % len(servidores)]
        log(f"carga {carga.nome} ({carga.descricao}), ordem {ordem}")

        maximos = {s: passo_maximo(carga, s, perfil, brutos, entrada, token) for s in ordem}
        taxa = FRACAO_TAXA * min(m["rps_mediana"] for m in maximos.values())
        log(f"carga {carga.nome}: taxa fixa {taxa:.0f} req/s")
        latencias = {s: passo_taxa(carga, s, taxa, perfil, brutos, entrada, token) for s in ordem}

        resultado["cargas"][carga.nome] = {
            "descricao": carga.descricao, "ordem": ordem, "taxa_fixa": round(taxa, 1),
            "servidores": {s: {"maximo": maximos[s], "taxa": latencias[s]} for s in servidores},
        }
        (pasta / "resumo.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2))
        if PAUSA_ENTRE_CARGAS and indice < len(cargas) - 1:
            rodar("docker", "compose", "stop", *SERVIDORES)
            log(f"pausa de {PAUSA_ENTRE_CARGAS} s para esfriar")
            time.sleep(PAUSA_ENTRE_CARGAS)

    resultado["metadados"]["fim"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    (pasta / "resumo.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2))
    rodar("docker", "compose", "stop", *SERVIDORES)
    log(f"pronto: {pasta.relative_to(RAIZ)}/resumo.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
