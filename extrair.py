"""Protótipo: tabela de preços de fornecedor (PDF) -> planilha com produto, variação e preço.

Uso:
    python extrair.py input/tabela.pdf -o saida/precos.xlsx
    python extrair.py input/tabela.pdf --sem-cache      # força chamadas reais à API
    python extrair.py input/tabela.pdf --anterior saida/precos_tabela26.xlsx

Fluxo:
    triagem por página -> texto nativo (código) ou visão (IA)
    -> notas livres interpretadas por IA -> normalização -> errata/promos -> validação
    -> diff contra a tabela anterior (opcional) -> planilha com fila de revisão humana
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Callable

from extrator import comparacao as cp
from extrator import pdf_nativo as pn
from extrator import planilha, regras
from extrator.ia import ClienteIA, IAIndisponivel
from extrator.modelo import CONFERIR, REVISAR


def processar(caminho_pdf: str, saida: str, usar_cache: bool = True,
              anterior: str | None = None,
              ao_vivo: Callable[[dict], None] | None = None) -> list:
    """Extrai a tabela e grava a planilha.

    `ao_vivo` recebe cada passo assim que ele termina, para quem quiser acompanhar o
    processamento em vez de só ler o Log no fim (é o que a interface web usa). Os eventos
    são os mesmos dados que já vão para a aba Log; nada é calculado a mais por causa dela.
    """
    def emitir(evento: dict) -> None:
        if ao_vivo is not None:
            ao_vivo(evento)

    ia = ClienteIA(usar_cache=usar_cache)
    log: list[list] = []

    def registrar(linha: list) -> None:
        log.append(linha)
        emitir({"tipo": "etapa", "etapa": linha[0], "metodo": linha[1], "detalhe": linha[2],
                "ia": linha[3], "segundos": linha[4]})

    linhas, notas_texto = [], []
    ctx = pn.Contexto()

    pdf = pn.abrir(caminho_pdf)
    emitir({"tipo": "documento", "paginas": len(pdf.pages)})
    repetidas = pn.linhas_repetidas(pdf)

    # 1) triagem + extração por página
    for n, page in enumerate(pdf.pages, 1):
        t0 = time.time()
        if pn.tem_texto(page):
            g = pn.ler_grade(page, n, ctx)
            c = pn.ler_cards(page, n)
            novas = g.linhas + c.linhas
            notas = pn.notas_livres(page, g.consumido + c.consumido, repetidas) + c.notas_de_card
            if notas:
                notas_texto.append(f"--- Página {n} ---\n" + "\n".join(notas))
            tipo = " + ".join(x for x, r in (("grade", g), ("cards", c)) if r.linhas) or "só texto"
            registrar([f"Página {n}", f"Texto nativo ({tipo})",
                        f"{len(novas)} preços; {len(notas)} linhas de nota livre", "não",
                        round(time.time() - t0, 2)])
        else:
            resp = ia.ler_pagina_escaneada(caminho_pdf, n, regras.validar_visao)
            novas = regras.linhas_de_visao(resp, n)
            ch = ia.chamadas[-1]
            registrar([f"Página {n}", "Sem texto (escaneada) → visão por IA",
                        f"{len(novas)} preços; modelo {ch.modelo} ({ch.fonte}); legibilidade "
                        f"{resp.get('legibilidade')}", "sim", round(time.time() - t0, 2)])
        linhas.extend(novas)

    # 2) notas livres -> IA estrutura condições, errata e promoções
    t0 = time.time()
    codigos = {l.codigo for l in linhas}
    notas = ia.interpretar_notas("\n".join(notas_texto), regras.catalogo(linhas),
                                 regras.validar_notas(codigos))
    ch = ia.chamadas[-1]
    registrar(["Notas livres", "IA (texto) → JSON estruturado",
                f"{len(notas.get('ajustes', []))} ajustes, {len(notas.get('condicoes', []))} condições; "
                f"modelo {ch.modelo} ({ch.fonte})", "sim", round(time.time() - t0, 2)])

    # 3) regras determinísticas
    grades = {g["grade"]: g["descricao"] for g in notas.get("grades", [])}
    regras.normalizar(linhas, grades)
    sem_alvo = regras.aplicar_ajustes(linhas, notas.get("ajustes", []))
    for s in sem_alvo:
        registrar(["Ajuste sem item", "Não aplicado", s, "-", 0])
    regras.validar(linhas)

    # 4) comparação com a tabela anterior (sem IA; só quando há com o que comparar)
    comp = None
    if anterior:
        t0 = time.time()
        tabela_anterior = cp.ler_planilha(anterior)
        comp = cp.comparar(linhas, tabela_anterior, notas.get("condicoes", []),
                           notas.get("metadados", {}))
        registrar(["Tabela anterior", f"Diff contra {Path(anterior).name}", comp.resumo(), "não",
                   round(time.time() - t0, 2)])
        for aviso in comp.avisos:
            registrar(["Tabela anterior", "Atenção", aviso, "-", 0])

    niveis = Counter(l.nivel for l in linhas)
    registrar(["Resumo", "Validação", f"{len(linhas)} linhas: " +
               ", ".join(f"{k} {v}" for k, v in sorted(niveis.items())), "-", ""])
    registrar(["Custo de IA", "Chamadas",
                f"{len(ia.chamadas)} chamadas ({sum(c.fonte == 'api' for c in ia.chamadas)} pagas, "
                f"{sum(c.fonte == 'cache' for c in ia.chamadas)} do cache); "
                f"IA usada em {sum(1 for r in log if r[3] == 'sim')} de {len(pdf.pages) + 1} etapas", "-", ""])

    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    planilha.gerar(saida, linhas, notas.get("metadados", {}), notas, log, comparacao=comp)

    emitir({"tipo": "fim",
            "linhas": len(linhas),
            "niveis": dict(niveis),
            "revisao": sum(1 for l in linhas for a in l.alertas if a.nivel in (REVISAR, CONFERIR)),
            "fornecedor": notas.get("metadados", {}).get("fornecedor", ""),
            "tabela": notas.get("metadados", {}).get("tabela_numero", ""),
            "chamadas_pagas": sum(c.fonte == "api" for c in ia.chamadas),
            "chamadas_cache": sum(c.fonte == "cache" for c in ia.chamadas)})
    return linhas


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("-o", "--saida", default="saida/precos_extraidos.xlsx")
    ap.add_argument("--sem-cache", action="store_true", help="ignora o cache e chama a API")
    ap.add_argument("--anterior", metavar="PLANILHA",
                    help="planilha do mês anterior gerada por este programa; "
                         "gera a aba Mudanças com o que entrou, saiu e mudou de preço")
    a = ap.parse_args()
    try:
        linhas = processar(a.pdf, a.saida, usar_cache=not a.sem_cache, anterior=a.anterior)
    except IAIndisponivel as e:
        print(f"ERRO: {e}", file=sys.stderr)
        return 2
    except (FileNotFoundError, ValueError) as e:
        print(f"ERRO na tabela anterior: {e}", file=sys.stderr)
        return 3
    n = Counter(l.nivel for l in linhas)
    print(f"{len(linhas)} linhas → {a.saida}")
    print("  " + " · ".join(f"{k}: {v}" for k, v in sorted(n.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
