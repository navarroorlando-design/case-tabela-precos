"""Leitura de páginas com camada de texto nativa: sem OCR e sem IA.

Usa as coordenadas de cada palavra (pdfplumber) para reconstruir:
  * tabelas em grade (cabeçalho com colunas + uma linha por código);
  * cards com linhas pontilhadas ("Freijó ........ R$ 6.850,00");
  * preços riscados (linha vetorial desenhada sobre o número);
  * todo o texto que sobra, enviado depois à IA como "notas livres".
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import pdfplumber

from .modelo import CODIGO_RE, CONFERIR, REVISAR, Linha, eh_preco, interpretar_preco

LEADER_RE = re.compile(r"\.{4,}")


# ---------------------------------------------------------------- utilitários
def _negrito(w) -> bool:
    return "Bold" in w["fontname"]


def palavras(page) -> list[dict]:
    ws = page.extract_words(extra_attrs=["fontname", "size"], keep_blank_chars=False)
    ws.sort(key=lambda w: (round(w["top"]), w["x0"]))
    # junta "sob" + "consulta" num único token de preço
    out: list[dict] = []
    for w in ws:
        if (out and w["text"].lower().startswith("consulta") and out[-1]["text"].lower() == "sob"
                and abs(out[-1]["top"] - w["top"]) < 3 and w["x0"] - out[-1]["x1"] < 8):
            prev = out[-1]
            prev.update(text="sob consulta", x1=w["x1"], bottom=max(prev["bottom"], w["bottom"]))
            continue
        out.append(dict(w))
    return out


def agrupar_linhas(ws: list[dict], tol: float = 3.0) -> list[list[dict]]:
    linhas: list[list[dict]] = []
    for w in sorted(ws, key=lambda w: (w["top"], w["x0"])):
        if linhas and abs(linhas[-1][0]["top"] - w["top"]) <= tol:
            linhas[-1].append(w)
        else:
            linhas.append([w])
    for ln in linhas:
        ln.sort(key=lambda w: w["x0"])
    return linhas


def texto(ln: list[dict]) -> str:
    return " ".join(w["text"] for w in ln).replace("(cid:127)", "•")


def _riscado(w: dict, page) -> bool:
    """True se uma linha horizontal desenhada atravessa o meio da palavra."""
    meio = (w["top"] + w["bottom"]) / 2
    alt = w["bottom"] - w["top"]
    candidatos = list(page.lines) + [r for r in page.rects if (r["bottom"] - r["top"]) < 1.5]
    for l in candidatos:
        if abs(l["top"] - l["bottom"]) > 1.5:
            continue
        if abs(l["top"] - meio) > alt * 0.35:
            continue
        sobre = min(l["x1"], w["x1"]) - max(l["x0"], w["x0"])
        if sobre > 0.6 * (w["x1"] - w["x0"]):
            return True
    return False


def _dentro(w: dict, box: tuple[float, float, float, float]) -> bool:
    x0, top, x1, bottom = box
    return w["x0"] >= x0 - 1 and w["x1"] <= x1 + 1 and w["top"] >= top - 1 and w["bottom"] <= bottom + 1


def _secao(ws: list[dict]) -> str:
    grandes = [w for w in ws if _negrito(w) and w["size"] >= 14]
    if not grandes:
        return ""
    sec = texto(agrupar_linhas(grandes)[0])
    return re.sub(r"\s*\(continua[çc][aã]o\)\s*", "", sec, flags=re.I).strip()


# ---------------------------------------------------------------- cabeçalho/rodapé
def linhas_repetidas(pdf) -> set[str]:
    """Textos que se repetem em 3+ páginas (cabeçalho e rodapé)."""
    cont: Counter[str] = Counter()
    for page in pdf.pages:
        vistos = {re.sub(r"\d+", "#", texto(ln)) for ln in agrupar_linhas(palavras(page))}
        cont.update(vistos)
    return {t for t, n in cont.items() if n >= 3}


# ---------------------------------------------------------------- tabela em grade
@dataclass
class Contexto:
    """Estado que atravessa páginas (produto que continua na página seguinte)."""
    produto: str = ""
    descricao: str = ""


@dataclass
class Resultado:
    linhas: list[Linha] = field(default_factory=list)
    consumido: list[tuple[float, float, float, float]] = field(default_factory=list)
    notas_de_card: list[str] = field(default_factory=list)


def ler_grade(page, n_pagina: int, ctx: Contexto) -> Resultado:
    res = Resultado()
    ws = palavras(page)
    linhas = agrupar_linhas(ws)
    cab = next((ln for ln in linhas if ln[0]["text"] == "Código" and len(ln) >= 4), None)
    if cab is None:
        return res

    # colunas = blocos de palavras do cabeçalho separados por espaço largo
    cols: list[dict] = []
    for w in cab:
        if cols and w["x0"] - cols[-1]["x1"] < 8:
            cols[-1].update(rotulo=cols[-1]["rotulo"] + " " + w["text"], x1=w["x1"])
        else:
            cols.append({"rotulo": w["text"], "x0": w["x0"], "x1": w["x1"]})

    topo = cab[0]["bottom"] + 2
    dados = [w for w in ws if w["top"] > topo]

    # colunas de preço: as que recebem números alinhados à direita
    def col_preco_mais_proxima(w):
        c = min(cols, key=lambda c: abs(c["x1"] - w["x1"]))
        return c if abs(c["x1"] - w["x1"]) < 30 else None

    precos_por_col = Counter(id(c) for w in dados if eh_preco(w["text"])
                             for c in [col_preco_mais_proxima(w)] if c)
    col_preco = [c for c in cols if precos_por_col[id(c)] > 0]
    col_texto = [c for c in cols if c not in col_preco]
    col_codigo, col_produto = col_texto[0], col_texto[1]

    codigos = [w for w in dados if CODIGO_RE.match(w["text"]) and w["x0"] < col_produto["x0"] - 4]
    secao = _secao(ws)

    for i, cod in enumerate(codigos):
        y0 = cod["top"] - 6
        y1 = codigos[i + 1]["top"] - 6 if i + 1 < len(codigos) else cod["top"] + 36
        faixa = [w for w in dados if y0 <= w["top"] < y1 and w is not cod]

        textos: dict[int, list[dict]] = {id(c): [] for c in col_texto}
        precos: dict[int, dict] = {}
        for w in faixa:
            c = col_preco_mais_proxima(w) if eh_preco(w["text"]) else None
            if c is not None and c in col_preco:
                precos[id(c)] = w
                continue
            alvo = [c for c in col_texto if c["x0"] - 8 <= w["x0"]]
            if alvo:
                textos[id(alvo[-1])].append(w)

        prod_ws = textos[id(col_produto)]
        nome = " ".join(w["text"] for w in prod_ws if _negrito(w))
        desc = " ".join(w["text"] for w in prod_ws if not _negrito(w))
        if nome:
            ctx.produto, ctx.descricao = nome, desc
        herdado = not nome

        modelo, medidas = [], ""
        for c in col_texto[2:]:
            t = " ".join(w["text"] for w in sorted(textos[id(c)], key=lambda w: (w["top"], w["x0"])))
            if "medida" in c["rotulo"].lower():
                medidas = t
            elif t:
                modelo.append(t)

        for c in col_preco:
            w = precos.get(id(c))
            bruto = w["text"] if w else ""
            ln = Linha(pagina=n_pagina, secao=secao, codigo=cod["text"], produto=ctx.produto,
                       descricao=ctx.descricao, modelo=" ".join(modelo), medidas=medidas,
                       rotulo=c["rotulo"], preco_texto=bruto, origem="texto nativo")
            if not w:
                ln.status = "ilegível"
                ln.alertar(REVISAR, f"Célula vazia na coluna '{c['rotulo']}'")
            if herdado:
                ln.observacao = "Nome do produto herdado da linha anterior (célula mesclada)"
            res.linhas.append(ln)

    if codigos:
        res.consumido.append((0, cab[0]["top"] - 2, page.width, codigos[-1]["top"] + 36))
        res.consumido.append((0, 0, page.width, cab[0]["top"]))  # título da seção
    return res


# ---------------------------------------------------------------- cards
def ler_cards(page, n_pagina: int) -> Resultado:
    res = Resultado()
    ws = palavras(page)
    secao = _secao(ws)
    caixas = [(r["x0"], r["top"], r["x1"], r["bottom"]) for r in page.rects
              if (r["x1"] - r["x0"]) > 150 and (r["bottom"] - r["top"]) > 50]

    for caixa in caixas:
        dentro = [w for w in ws if _dentro(w, caixa)]
        linhas = agrupar_linhas(dentro, tol=2.5)
        if not any(LEADER_RE.search(w["text"]) for ln in linhas for w in ln):
            continue  # caixa sem itens com preço (ex.: errata) -> vira nota livre

        titulo, descricao, codigo, spec = "", [], "", ""
        codigos_card: list[str] = []
        rodapes: list[str] = []
        for ln in linhas:
            primeiro = ln[0]
            if not titulo and _negrito(primeiro) and primeiro["size"] >= 10:
                titulo = texto(ln)
            elif CODIGO_RE.match(primeiro["text"]) and _negrito(primeiro):
                codigo = primeiro["text"]
                codigos_card.append(codigo)
                spec = texto(ln[1:]).lstrip("· ").strip()
            elif primeiro["text"].startswith("*"):
                rodapes.append(texto(ln))
            elif any(LEADER_RE.search(w["text"]) for w in ln):
                res.linhas.append(_item_de_card(ln, page, n_pagina, secao, titulo,
                                                " ".join(descricao), codigo, spec))
            elif not codigo:
                descricao.append(texto(ln))

        for r in rodapes:
            res.notas_de_card.append(f"[Nota do card '{titulo}' ({', '.join(codigos_card)})] {r}")
        res.consumido.append(caixa)
    return res


def _item_de_card(ln, page, n_pagina, secao, titulo, descricao, codigo, spec) -> Linha:
    i_leader = next(i for i, w in enumerate(ln) if LEADER_RE.search(w["text"]))
    rotulo = " ".join(w["text"] for w in ln[:i_leader])
    marcador = rotulo.endswith("*")
    rotulo = rotulo.rstrip("*").strip()

    valores = [w for w in ln[i_leader + 1:] if w["text"] != "R$"]
    precos = [w for w in valores if eh_preco(w["text"])]

    medidas = spec if re.search(r"×|Ø", spec) else ""
    modelo = "" if medidas else spec
    linha = Linha(pagina=n_pagina, secao=secao, codigo=codigo, produto=titulo, descricao=descricao,
                  modelo=modelo, medidas=medidas.replace(" cm", "").strip(), rotulo=rotulo,
                  origem="texto nativo")
    if marcador:
        linha.observacao = "Item marcado com * (ver nota do card)"

    if not precos:
        linha.status = "ilegível"
        linha.alertar(REVISAR, "Nenhum preço encontrado na linha do item")
        return linha

    riscados = [w for w in precos if _riscado(w, page)]
    vigentes = [w for w in precos if w not in riscados]
    if len(vigentes) != 1:
        linha.preco_texto = " | ".join(w["text"] for w in precos)
        linha.alertar(REVISAR, "Mais de um preço na linha sem indicação de qual vale")
        return linha

    linha.preco_texto = vigentes[0]["text"]
    if riscados:
        valor_riscado, _, _ = interpretar_preco(riscados[0]["text"])
        linha.observacao = (linha.observacao + "; " if linha.observacao else "") + \
            f"Preço riscado no PDF: {riscados[0]['text']}"
        linha.preco_impresso = valor_riscado  # guardado; regras decidem se é preço-base de promoção
        linha.alertar(CONFERIR, "Preço riscado detectado (linha desenhada sobre o valor)")
    return linha


# ---------------------------------------------------------------- notas livres
def notas_livres(page, consumido, repetidas: set[str]) -> list[str]:
    ws = [w for w in palavras(page) if not any(_dentro(w, b) for b in consumido)]
    saida = []
    for ln in agrupar_linhas(ws):
        t = texto(ln)
        if re.sub(r"\d+", "#", t) in repetidas:
            continue
        saida.append(t)
    return saida


def abrir(caminho: str):
    return pdfplumber.open(caminho)


def tem_texto(page) -> bool:
    return len(page.chars) >= 20
