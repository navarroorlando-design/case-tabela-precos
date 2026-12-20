"""Regras determinísticas: normalização, aplicação de notas e validação.

Aqui não há IA. Tudo que a IA devolve passa por estas regras antes de virar dado.
"""
from __future__ import annotations

import statistics
from collections import defaultdict

from .modelo import (CODIGO_RE, CONFERIR, INFO, REVISAR, Linha, classificar_rotulo,
                     interpretar_preco)


def _br(v: float) -> str:
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _data_br(iso: str | None) -> str:
    if not iso or len(iso) != 10:
        return iso or ""
    a, m, d = iso.split("-")
    return f"{d}/{m}/{a}"


# ---------------------------------------------------------------- visão -> linhas
def validar_visao(resp: dict) -> list[str]:
    """Usado para decidir se escala para um modelo maior."""
    problemas = []
    for it in resp.get("itens", []):
        if not CODIGO_RE.match(it.get("codigo", "")):
            problemas.append(f"código fora do padrão: {it.get('codigo')}")
        for p in it.get("precos", []):
            _, status, _ = interpretar_preco(p["valor_impresso"])
            if status == "ilegível":
                problemas.append(f"{it.get('codigo')} {p['variacao']}: '{p['valor_impresso']}'")
    if not resp.get("itens"):
        problemas.append("nenhum item")
    return problemas


def linhas_de_visao(resp: dict, n_pagina: int) -> list[Linha]:
    linhas = []
    for it in resp["itens"]:
        for p in it["precos"]:
            ln = Linha(pagina=n_pagina, secao=resp.get("secao", ""), codigo=it["codigo"],
                       produto=it["produto"], descricao=it.get("descricao") or "",
                       modelo=it.get("modelo") or "", medidas=it.get("medidas") or "",
                       rotulo=p["variacao"], preco_texto=p["valor_impresso"], origem="visão (IA)")
            ln.alertar(CONFERIR, "Página escaneada lida por IA (sem segundo canal de checagem)",
                       f"Conferir contra a página {n_pagina} do PDF")
            linhas.append(ln)
    return linhas


# ---------------------------------------------------------------- notas
def validar_notas(codigos: set[str]):
    def _v(resp: dict) -> list[str]:
        return [f"ajuste cita código inexistente: {a['codigo']}"
                for a in resp.get("ajustes", []) if a["codigo"] not in codigos]
    return _v


def catalogo(linhas: list[Linha]) -> str:
    por_cod: dict[str, list[str]] = defaultdict(list)
    nomes = {}
    for l in linhas:
        nomes[l.codigo] = l.produto
        por_cod[l.codigo].append(l.rotulo)
    return "\n".join(f"{c} ({nomes[c]}): {', '.join(v)}" for c, v in por_cod.items())


# ---------------------------------------------------------------- normalização
def normalizar(linhas: list[Linha], grades: dict[str, str]) -> None:
    nomes_grade = {g.lower() for g in grades}
    for l in linhas:
        if l.preco_texto:
            valor, status, aviso = interpretar_preco(l.preco_texto)
            l.preco, l.status = valor, status
            if aviso:
                l.alertar(INFO if status == "ativo" else REVISAR, aviso)
        l.acabamento, l.revestimento = classificar_rotulo(l.rotulo, nomes_grade)
        if l.revestimento and l.revestimento.lower() in nomes_grade:
            desc = next(d for g, d in grades.items() if g.lower() == l.revestimento.lower())
            if desc.lower() != l.revestimento.lower():
                l.revestimento = f"{l.revestimento} ({desc})"
        if l.status == "indisponível":
            l.observacao = _juntar(l.observacao, "Variação indisponível: o PDF marca esta combinação com traço.")


# ---------------------------------------------------------------- ajustes da errata / rodapés
def aplicar_ajustes(linhas: list[Linha], ajustes: list[dict]) -> list[str]:
    """Aplica os ajustes estruturados pela IA. Retorna ajustes que não casaram com nenhuma linha."""
    sem_alvo = []
    for a in ajustes:
        alvo = [l for l in linhas if l.codigo == a["codigo"] and
                (not a.get("variacao_contem") or a["variacao_contem"].lower() in l.rotulo.lower())]
        if not alvo:
            sem_alvo.append(a["texto_original"])
            continue
        for l in alvo:
            if a["tipo"] == "correcao_preco" and a.get("preco") is not None:
                l.preco_impresso, l.preco = l.preco, float(a["preco"])
                l.status = "ativo"
                l.observacao = _juntar(l.observacao, f"Corrigido pela errata: {a['texto_original']}")
                l.alertar(CONFERIR, "Preço substituído pela errata do fornecedor",
                          f"Impresso {_br(l.preco_impresso) if l.preco_impresso else '—'} → errata {_br(l.preco)}")
            elif a["tipo"] == "fim_de_linha":
                l.observacao = _juntar(l.observacao, f"Sai de linha em {_data_br(a.get('valido_ate'))}")
                l.alertar(INFO, f"Item sai de linha em {_data_br(a.get('valido_ate'))}")
            elif a["tipo"] == "promocao":
                _aplicar_promocao(l, a)
    return sem_alvo


def _aplicar_promocao(l: Linha, a: dict) -> None:
    """Promoção: o preço vigente impresso vira preço promocional; o preço-base volta a ser o cheio.

    Cruza dois canais independentes: a linha riscada no PDF (geometria) e o texto da nota (IA).
    """
    preco_vigente = l.preco
    base_nota = a.get("preco_apos")
    base_risco = l.preco_impresso  # valor riscado detectado pela geometria
    l.preco_promo = a.get("preco") or preco_vigente
    l.promo_ate = _data_br(a.get("valido_ate"))
    l.preco = base_nota or base_risco
    l.preco_impresso = None
    if l.preco is not None and l.preco_promo is not None and l.promo_ate:
        l.observacao = (
            f"Preço-base {_br(l.preco)}. "
            f"Promoção {_br(l.preco_promo)} com vigência até {l.promo_ate}, "
            f"válida para pedidos até essa data. "
            f"Depois de {l.promo_ate} volta a valer o preço-base {_br(l.preco)}."
        )
    if base_nota and base_risco and abs(base_nota - base_risco) < 0.01:
        # confirmação cruzada: o alerta de "riscado detectado" deixa de exigir conferência
        l.alertas = [x for x in l.alertas if "riscado" not in x.motivo]
        l.alertar(INFO, "Promoção confirmada por dois canais: preço riscado no PDF = preço da nota",
                  f"Base {_br(l.preco)}; promo {_br(l.preco_promo)} até {l.promo_ate}")
    else:
        l.alertar(REVISAR, "Promoção sem confirmação cruzada (risco no PDF ≠ texto da nota)",
                  f"Risco: {base_risco}; nota: {base_nota}")


def _juntar(a: str, b: str) -> str:
    return f"{a}; {b}" if a else b


# ---------------------------------------------------------------- validação
def validar(linhas: list[Linha]) -> None:
    # 1) preço fora da curva entre variações do mesmo item (mesmo código + modelo)
    grupos: dict[tuple, list[Linha]] = defaultdict(list)
    for l in linhas:
        grupos[(l.codigo, l.modelo, l.medidas)].append(l)
    for grupo in grupos.values():
        valores = [l.preco for l in grupo if l.preco]
        if len(valores) < 3:
            continue
        mediana = statistics.median(valores)
        for l in grupo:
            if not l.preco:
                continue
            razao = l.preco / mediana
            if razao < 0.5 or razao > 2.0:
                sug = _sugerir_digito(l.preco, mediana)
                l.alertar(REVISAR, f"Preço fora da curva: {razao:.0%} da mediana das variações "
                                   f"({_br(mediana)})", sug)

    # 2) sequência de grades deve crescer (Grade 1 < Grade 2 < ... < Couro),
    #    comparando só dentro do mesmo acabamento (Freijó com Freijó)
    por_acabamento: dict[tuple, list[Linha]] = defaultdict(list)
    for l in linhas:
        por_acabamento[(l.codigo, l.modelo, l.medidas, l.acabamento)].append(l)
    for grupo in por_acabamento.values():
        seq = [l for l in grupo if l.revestimento and l.preco]
        for anterior, atual in zip(seq, seq[1:]):
            if atual.preco < anterior.preco and not any("fora da curva" in x.motivo for x in atual.alertas + anterior.alertas):
                atual.alertar(REVISAR, f"Preço menor que a grade anterior ({anterior.rotulo}: {_br(anterior.preco)})")

    # 3) campos obrigatórios e duplicidade
    vistos: dict[tuple, Linha] = {}
    for l in linhas:
        if not CODIGO_RE.match(l.codigo):
            l.alertar(REVISAR, f"Código fora do padrão: '{l.codigo}'")
        if not l.produto:
            l.alertar(REVISAR, "Produto sem nome")
        if l.status == "ativo" and (l.preco is None or l.preco <= 0):
            l.alertar(REVISAR, "Item ativo sem preço válido")
        if l.status == "sob consulta":
            l.alertar(INFO, "Preço sob consulta: não cadastrar valor")
        chave = (l.codigo, l.variacao)
        if chave in vistos:
            l.alertar(REVISAR, "Linha duplicada (mesmo código e variação)")
        vistos[chave] = l


def _sugerir_digito(valor: float, referencia: float) -> str:
    for fator, desc in ((10, "falta um dígito"), (0.1, "dígito a mais")):
        cand = valor * fator
        if 0.7 < cand / referencia < 1.4:
            return f"Provável {_br(cand)} ({desc}). Confirmar com o fornecedor."
    return "Confirmar com o fornecedor."
