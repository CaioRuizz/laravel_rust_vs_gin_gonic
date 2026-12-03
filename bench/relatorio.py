#!/usr/bin/env python3
"""Gera o relatório (docs/relatorio.md + gráficos SVG em docs/relatorio/) a partir de um resumo.json.

Só biblioteca padrão. Uso: python3 bench/relatorio.py [resultados/<execucao>/resumo.json]
Sem argumento, usa a execução `completo` mais recente. A interpretação escrita à mão fica em
docs/relatorio-leitura.md e entra no relatório sem ser sobrescrita.
"""

from __future__ import annotations

import json
import sys
from html import escape
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA_MD = RAIZ / "docs" / "relatorio.md"
SAIDA_SVG = RAIZ / "docs" / "relatorio"
LEITURA = RAIZ / "docs" / "relatorio-leitura.md"

SERVIDORES = ["laravel-rust", "gin-pgx", "gin-gorm"]
NOMES = {"laravel-rust": "Laravel Rust", "gin-pgx": "Gin + pgx", "gin-gorm": "Gin + GORM"}
REFERENCIA = "gin-pgx"

# Paleta categórica de referência (slots 1–3), validada em todos os pares, claro e escuro.
CORES = {
    "laravel-rust": ("#2a78d6", "#3987e5"),
    "gin-pgx": ("#eb6834", "#d95926"),
    "gin-gorm": ("#1baf7a", "#199e70"),
}

# Limiares para apontar o gargalo de uma medição (média de CPU durante a rodada).
CPU_SATURADA_PCT = 160  # 80% de 2 CPUs (servidor e Postgres têm 2 cada)

# Uma latência é "instável" quando a pior rodada válida passa de 3× a melhor: a mediana de 3 rodadas
# então depende de qual rodada pegou uma pausa do ambiente (ex.: fsync do disco), não do servidor.
INSTABILIDADE_RAZAO = 3


# --- Números -------------------------------------------------------------------------------


def numero(valor: float, casas: int = 0) -> str:
    """Formata no padrão brasileiro: 12.345,6."""
    texto = f"{valor:,.{casas}f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def gargalo(servidor_cpu: float | None, banco_cpu: float | None) -> str:
    if banco_cpu is not None and banco_cpu >= CPU_SATURADA_PCT:
        return "banco"
    if servidor_cpu is not None and servidor_cpu >= CPU_SATURADA_PCT:
        return "servidor"
    return "outro"


def faixa_p99(taxa: dict) -> tuple[float, float]:
    valores = [r["latencia_ms"]["p99"] for r in taxa["rodadas"] if "p99" in r.get("latencia_ms", {})]
    return (min(valores), max(valores)) if valores else (0.0, 0.0)


def instavel(taxa: dict) -> bool:
    minimo, maximo = faixa_p99(taxa)
    return minimo > 0 and maximo > INSTABILIDADE_RAZAO * minimo


def limite_da_carga(gargalos: list[str]) -> str:
    """O limite comum aos servidores; se cada um bate num limite diferente, diz isso."""
    mais_comum = max(set(gargalos), key=gargalos.count)
    if gargalos.count(mais_comum) == 1 and len(gargalos) > 1:
        return "varia"
    return mais_comum


DESCRICAO_GARGALO = {
    "varia": "varia por servidor (ver Recursos)",
    "servidor": "CPU do servidor",
    "banco": "CPU do Postgres",
    "outro": "nenhuma CPU no teto (espera de disco/rede)",
}


def relativos(carga: dict) -> dict[str, tuple[float, float, float]]:
    """Vazão de cada servidor relativa à referência: (mediana, mínimo, máximo)."""
    base = carga["servidores"][REFERENCIA]["maximo"]["rps_mediana"]
    saida = {}
    for servidor in SERVIDORES:
        maximo = carga["servidores"][servidor]["maximo"]
        saida[servidor] = (maximo["rps_mediana"] / base, maximo["rps_min"] / base, maximo["rps_max"] / base)
    return saida


# --- SVG -----------------------------------------------------------------------------------

ESTILO = """
<style>
  .s { --surface:#fcfcfb; --t1:#0b0b0b; --t2:#52514e; --t3:#8a8984; --grade:#e4e3df;
       --c-laravel-rust:#2a78d6; --c-gin-pgx:#eb6834; --c-gin-gorm:#1baf7a; }
  @media (prefers-color-scheme: dark) {
    .s { --surface:#1a1a19; --t1:#f0efec; --t2:#c3c2b7; --t3:#8f8e86; --grade:#33332f;
         --c-laravel-rust:#3987e5; --c-gin-pgx:#d95926; --c-gin-gorm:#199e70; }
  }
  text { font-family: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: var(--t2); font-size: 12px; }
  .titulo { fill: var(--t1); font-size: 15px; font-weight: 600; }
  .sub { fill: var(--t2); font-size: 12px; }
  .rotulo { fill: var(--t1); font-size: 12px; }
  .valor { fill: var(--t1); font-size: 11px; }
  .eixo { fill: var(--t3); font-size: 11px; }
  .grade { stroke: var(--grade); stroke-width: 1; }
  .ref { stroke: var(--t3); stroke-width: 1; stroke-dasharray: 4 3; }
  .faixa { stroke: var(--t1); stroke-width: 1.5; opacity: .55; }
</style>
"""


def barra(x: float, y: float, largura: float, altura: float, servidor: str) -> str:
    """Barra horizontal com a ponta de dados arredondada (4 px) e a base reta."""
    largura = max(largura, 1.0)
    raio = min(4.0, largura / 2, altura / 2)
    return (f'<path fill="var(--c-{servidor})" d="M{x:.1f},{y:.1f} h{largura - raio:.1f} '
            f'a{raio},{raio} 0 0 1 {raio},{raio} v{altura - 2 * raio:.1f} a{raio},{raio} 0 0 1 {-raio},{raio} '
            f'h{-(largura - raio):.1f} z"/>')


def legenda(x: float, y: float) -> str:
    partes, cursor = [], x
    for servidor in SERVIDORES:
        partes.append(f'<rect x="{cursor}" y="{y - 9}" width="10" height="10" rx="2" fill="var(--c-{servidor})"/>')
        partes.append(f'<text class="rotulo" x="{cursor + 15}" y="{y}">{NOMES[servidor]}</text>')
        cursor += 15 + 8 * len(NOMES[servidor]) + 22
    return "".join(partes)


def documento(largura: int, altura: int, titulo: str, subtitulo: str, corpo: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="s" width="{largura}" height="{altura}" '
            f'viewBox="0 0 {largura} {altura}" role="img" aria-label="{escape(titulo)}">{ESTILO}'
            f'<rect width="100%" height="100%" rx="8" fill="var(--surface)"/>'
            f'<text class="titulo" x="20" y="30">{escape(titulo)}</text>'
            f'<text class="sub" x="20" y="50">{escape(subtitulo)}</text>{legenda(20, 76)}{corpo}</svg>')


def grafico_vazao_relativa(cargas: dict) -> str:
    largura, esquerda, direita = 760, 190, 70
    altura_barra, vao, grupo = 10, 2, 50
    topo = 100
    escala_max = max(max(r[2] for r in relativos(c).values()) for c in cargas.values())
    escala_max = max(1.2, (int(escala_max * 4) + 1) / 4)
    area = largura - esquerda - direita
    x_de = lambda v: esquerda + v * area / escala_max  # noqa: E731

    partes = []
    altura = topo + grupo * len(cargas) + 30
    passo = 0.25 if escala_max <= 2 else 0.5
    marca = 0.0
    while marca <= escala_max + 1e-9:
        x = x_de(marca)
        partes.append(f'<line class="grade" x1="{x:.1f}" y1="{topo - 8}" x2="{x:.1f}" y2="{altura - 28}"/>')
        partes.append(f'<text class="eixo" x="{x:.1f}" y="{altura - 12}" text-anchor="middle">{numero(marca, 2)}×</text>')
        marca += passo
    x1 = x_de(1.0)
    partes.append(f'<line class="ref" x1="{x1:.1f}" y1="{topo - 8}" x2="{x1:.1f}" y2="{altura - 28}"/>')

    for indice, (nome, carga) in enumerate(cargas.items()):
        y0 = topo + indice * grupo
        partes.append(f'<text class="rotulo" x="{esquerda - 12}" y="{y0 + 19}" text-anchor="end">{escape(carga["descricao"])}</text>')
        for posicao, (servidor, (mediana, minimo, maximo)) in enumerate(relativos(carga).items()):
            y = y0 + posicao * (altura_barra + vao)
            partes.append(barra(esquerda, y, x_de(mediana) - esquerda, altura_barra, servidor))
            if maximo - minimo > 0.005:
                partes.append(f'<line class="faixa" x1="{x_de(minimo):.1f}" y1="{y + 5}" x2="{x_de(maximo):.1f}" y2="{y + 5}"/>')
            partes.append(f'<text class="valor" x="{max(x_de(mediana), x_de(maximo)) + 6:.1f}" y="{y + 9}">{numero(mediana, 2)}×</text>')

    return documento(largura, altura, "Vazão máxima relativa ao Gin + pgx",
                     "Mediana das rodadas (1,00× = Gin + pgx); traço = faixa entre a pior e a melhor rodada. Maior é melhor.",
                     "".join(partes))


def grafico_pequenos(cargas: dict, titulo: str, subtitulo: str, valor_de, unidade: str, casas: int,
                     subtitulo_painel, nota_de=lambda carga, servidor: "") -> str:
    """Pequenos múltiplos: um painel por carga, cada um com a própria escala."""
    colunas, largura_painel, altura_painel = 2, 360, 96
    largura = 20 + colunas * largura_painel + 20
    linhas = (len(cargas) + colunas - 1) // colunas
    topo = 96
    altura = topo + linhas * altura_painel + 10
    partes = []
    for indice, (nome, carga) in enumerate(cargas.items()):
        coluna, linha = indice % colunas, indice // colunas
        x0, y0 = 20 + coluna * largura_painel, topo + linha * altura_painel
        valores = {s: valor_de(carga, s) for s in SERVIDORES}
        maior = max(valores.values()) or 1
        partes.append(f'<text class="rotulo" x="{x0}" y="{y0 + 14}" font-weight="600">{escape(carga["descricao"])}</text>')
        partes.append(f'<text class="eixo" x="{x0}" y="{y0 + 30}">{escape(subtitulo_painel(carga))}</text>')
        area = largura_painel - 120 - 70
        for posicao, servidor in enumerate(SERVIDORES):
            y = y0 + 40 + posicao * 14
            partes.append(f'<text class="eixo" x="{x0 + 112}" y="{y + 9}" text-anchor="end">{NOMES[servidor]}</text>')
            comprimento = valores[servidor] / maior * area
            partes.append(barra(x0 + 120, y, comprimento, 10, servidor))
            partes.append(f'<text class="valor" x="{x0 + 120 + comprimento + 6:.1f}" y="{y + 9}">{numero(valores[servidor], casas)} {unidade}{escape(nota_de(carga, servidor))}</text>')
    return documento(largura, altura, titulo, subtitulo, "".join(partes))


# --- Markdown ------------------------------------------------------------------------------


def tabela(cabecalho: list[str], linhas: list[list[str]], alinhamento: str) -> str:
    saida = ["| " + " | ".join(cabecalho) + " |", "|" + "|".join(alinhamento) + "|"]
    saida += ["| " + " | ".join(linha) + " |" for linha in linhas]
    return "\n".join(saida)


def secao_vazao(cargas: dict) -> str:
    linhas = []
    for carga in cargas.values():
        linha = [carga["descricao"]]
        gargalos = []
        for servidor in SERVIDORES:
            maximo = carga["servidores"][servidor]["maximo"]
            mediana = maximo["rodada_mediana"]
            linha.append(f'{numero(maximo["rps_mediana"])} ({numero(maximo["rps_min"])}–{numero(maximo["rps_max"])})')
            gargalos.append(gargalo(mediana["servidor"].get("cpu_media_pct"), mediana["banco"].get("cpu_media_pct")))
        linha.append(DESCRICAO_GARGALO[limite_da_carga(gargalos)])
        linhas.append(linha)
    return tabela(["Carga", *[f"{NOMES[s]} (req/s)" for s in SERVIDORES], "Limite"], linhas,
                  [":--", "--:", "--:", "--:", ":--"])


def secao_recursos(cargas: dict) -> str:
    linhas = []
    for carga in cargas.values():
        for servidor in SERVIDORES:
            maximo = carga["servidores"][servidor]["maximo"]
            r = maximo["rodada_mediana"]
            linhas.append([
                carga["descricao"], NOMES[servidor],
                f'{numero(r["servidor"].get("cpu_media_pct", 0))}%',
                f'{numero(r["banco"].get("cpu_media_pct", 0))}%',
                f'{numero(r["gerador"].get("cpu_media_pct", 0))}%',
                f'{numero(maximo["mem_ociosa_mib"], 1)}',
                f'{numero(r["servidor"].get("mem_max_mib", 0), 1)}',
            ])
    return tabela(["Carga", "Servidor", "CPU servidor", "CPU Postgres", "CPU gerador", "Memória ociosa (MiB)",
                   "Memória pico (MiB)"], linhas, [":--", ":--", "--:", "--:", "--:", "--:", "--:"])


def secao_latencia(cargas: dict) -> str:
    linhas = []
    for carga in cargas.values():
        for servidor in SERVIDORES:
            taxa = carga["servidores"][servidor]["taxa"]
            lat = taxa["latencia_ms"]
            descartadas = taxa["descartadas"]
            nota = "—" if not descartadas else f'{len(descartadas)} ({", ".join(d["inicio_local"] for d in descartadas)})'
            minimo, maximo = faixa_p99(taxa)
            p99 = f'{numero(lat.get("p99", 0), 2)} ({numero(minimo, 2)}–{numero(maximo, 2)})'
            if instavel(taxa):
                p99 += " ⚠"
            linhas.append([
                carga["descricao"], numero(carga["taxa_fixa"]), NOMES[servidor],
                numero(lat.get("p50", 0), 2), p99, numero(lat.get("p99.9", 0), 2),
                f'{len(taxa["rodadas"])}', nota,
            ])
    return tabela(["Carga", "Taxa fixa (req/s)", "Servidor", "p50 (ms)", "p99 (ms)", "p99,9 (ms)", "Rodadas válidas",
                   "Descartadas (início, UTC)"], linhas, [":--", "--:", ":--", "--:", "--:", "--:", "--:", ":--"])


def gerar(resumo: Path) -> None:
    dados = json.loads(resumo.read_text())
    meta, cargas = dados["metadados"], dados["cargas"]
    SAIDA_SVG.mkdir(parents=True, exist_ok=True)

    (SAIDA_SVG / "vazao-relativa.svg").write_text(grafico_vazao_relativa(cargas))
    (SAIDA_SVG / "latencia-p99.svg").write_text(grafico_pequenos(
        cargas, "Latência p99 a taxa fixa",
        "Mediana das rodadas; mesma taxa para os três em cada carga (50% da menor vazão). Menor é melhor.",
        lambda c, s: c["servidores"][s]["taxa"]["latencia_ms"].get("p99", 0), "ms", 2,
        lambda c: f'taxa fixa de {numero(c["taxa_fixa"])} req/s'
                  + (" · ⚠ instável entre rodadas" if any(instavel(c["servidores"][s]["taxa"]) for s in SERVIDORES) else ""),
        lambda c, s: " ⚠" if instavel(c["servidores"][s]["taxa"]) else ""))
    (SAIDA_SVG / "memoria-pico.svg").write_text(grafico_pequenos(
        cargas, "Memória do servidor no pico (RSS)",
        "Maior amostra do docker stats na rodada mediana de vazão máxima. Menor é melhor.",
        lambda c, s: c["servidores"][s]["maximo"]["rodada_mediana"]["servidor"].get("mem_max_mib", 0), "MiB", 1,
        lambda c: "vazão máxima, 64 conexões"))

    parametros = meta["parametros"]
    leitura = LEITURA.read_text().strip() if LEITURA.exists() else "_Interpretação ainda não escrita._"
    execucao = resumo.parent.name
    md = f"""# Relatório: Laravel Rust × Gin

> Gerado por `make relatorio` a partir de `resultados/{execucao}/resumo.json`. Não edite à mão: a
> interpretação fica em [`relatorio-leitura.md`](relatorio-leitura.md).

**Rodada:** perfil `{meta["perfil"]}`, de {meta["inicio"]} a {meta.get("fim", "?")} (UTC), commit
`{meta["git"]}`{" (com alterações locais)" if meta.get("git_sujo") else ""}.
**Máquina:** {meta["maquina"]}, VM com {meta["docker"]["cpus"]} vCPU e {numero(meta["docker"]["memoria_gib"], 1)} GiB
(`{meta.get("ambiente", "local")}`), Docker {meta["docker"]["versao"]}, kernel {meta["docker"]["kernel"]}.
**Método:** {parametros["rodadas"]} rodadas de {parametros["duracao"]} s de vazão máxima com
{parametros["concorrencia_maxima"]} conexões, após {parametros["aquecimento"]} s de aquecimento; depois
{parametros["rodadas"]} rodadas válidas de {parametros["duracao_taxa"]} s a taxa fixa
({numero(parametros["fracao_taxa"] * 100)}% da menor vazão máxima), com {parametros["concorrencia_taxa"]} conexões e
correção de *coordinated omission*. Servidor com 2 CPUs, Postgres com 2, gerador (`oha`) com
{parametros["cpus_oha"]}, cada um em núcleos próprios. Detalhes nas ADRs [0002](adr/0002-ambiente-e-metodo-de-medicao.md),
[0005](adr/0005-detalhes-do-metodo-de-carga.md) e [0006](adr/0006-vm-de-benchmark-como-referencia.md).

{leitura}

## Vazão máxima

![Vazão máxima relativa ao Gin + pgx](relatorio/vazao-relativa.svg)

Mediana das rodadas, com a faixa entre a pior e a melhor entre parênteses. "Limite"
aponta o recurso no teto durante a medição (CPU média ≥ {CPU_SATURADA_PCT}% de 200%).

{secao_vazao(cargas)}

## Latência a taxa fixa

![Latência p99 a taxa fixa](relatorio/latencia-p99.svg)

Mediana das rodadas válidas. Ao lado do p99, a faixa entre a melhor e a pior rodada; ⚠ marca as
medianas instáveis (pior rodada acima de {INSTABILIDADE_RAZAO}× a melhor), que dependem de qual rodada
pegou uma pausa do ambiente e não devem ser comparadas entre servidores.

{secao_latencia(cargas)}

## Recursos durante a vazão máxima

![Memória do servidor no pico](relatorio/memoria-pico.svg)

CPU média na rodada mediana (100% = 1 CPU; servidor e Postgres têm 2 CPUs cada).

{secao_recursos(cargas)}

**Tamanho das imagens:** {", ".join(f"`{imagem}` {numero(tamanho, 1)} MiB" for imagem, tamanho in meta["imagens_mib"].items())}.
"""
    SAIDA_MD.write_text(md)
    print(f"gerado: {SAIDA_MD.relative_to(RAIZ)} e {SAIDA_SVG.relative_to(RAIZ)}/*.svg")


def resumo_mais_recente() -> Path:
    candidatos = sorted((RAIZ / "resultados").glob("*-completo/resumo.json"))
    if not candidatos:
        sys.exit("nenhuma execução 'completo' em resultados/; passe o caminho do resumo.json")
    return candidatos[-1]


if __name__ == "__main__":
    gerar(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else resumo_mais_recente())
