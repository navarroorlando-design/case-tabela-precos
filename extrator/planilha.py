"""Geração da planilha final (openpyxl), no padrão visual da Novo Ambiente.

Referência: bloco preto com o logo em três linhas, faixa vermelha #C8102E,
cabeçalho preto, linhas de conferência em ocre. O vermelho é cor de marca,
não de erro.
"""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.page import PageMargins

from . import comparacao as cp
from .modelo import CONFERIR, INFO, REVISAR, Linha

# --- identidade Novo Ambiente (site + planilha de referência do case)
PRETO = "111111"
VERMELHO = "C8102E"
BRANCO = "FFFFFF"
APOIO = "5C5C5A"
MUTED = "6E6E6E"
OCRE = "F6EEDD"
OCRE_TEXTO = "7A520F"
FILL_PRETO = PatternFill("solid", fgColor=PRETO)
FILL_VERMELHO = PatternFill("solid", fgColor=VERMELHO)
FILL_OCRE = PatternFill("solid", fgColor=OCRE)
FILL_BRANCO = PatternFill("solid", fgColor=BRANCO)
FILL_CAB = PatternFill("solid", fgColor=PRETO)

FONTE_LOGO = Font(name="Arial", size=10, bold=True, color=BRANCO)
FONTE_TITULO = Font(name="Arial", size=15, color=PRETO)
FONTE_SUB = Font(name="Arial", size=10, color=APOIO)
FONTE_NOTA = Font(name="Arial", size=9, color=MUTED)
FONTE_SECAO = Font(name="Arial", size=12, bold=True, color=PRETO)
FONTE_CAB = Font(name="Arial", size=10, bold=True, color=BRANCO)
FONTE_CEL = Font(name="Arial", size=10, color=PRETO)
FONTE_CEL_APOIO = Font(name="Arial", size=10, color=APOIO)
FONTE_CODIGO = Font(name="Courier New", size=10, color=PRETO)
FONTE_OCRE = Font(name="Arial", size=10, color=OCRE_TEXTO)
FONTE_KPI = Font(name="Arial", size=14, bold=True, color=PRETO)
FONTE_KPI_OCRE = Font(name="Arial", size=14, bold=True, color=OCRE_TEXTO)

MOEDA = '#,##0.00;-#,##0.00;"—"'
PORCENTO = "+0.0%;-0.0%;0.0%"

ABA_ITENS = "Itens"
ABA_RESUMO = "Resumo"
ABA_CONDICOES = "Condições"
CABECALHO_ITENS = 6  # linha do cabeçalho da tabela
PRIMEIRA_LINHA = 7


def _origem(linha: Linha) -> str:
    return "IA (imagem)" if "IA" in (linha.origem or "") or "visão" in (linha.origem or "") else "Texto do PDF"


def _preco_celula(linha: Linha):
    if linha.status == "sob consulta":
        return "sob consulta"
    if linha.status == "indisponível" or linha.preco is None:
        return "indisponível"
    return linha.preco


def _conferir(linha: Linha) -> str:
    partes = [a.motivo for a in linha.alertas if a.nivel in (REVISAR, CONFERIR)]
    if linha.status == "sob consulta" and not any("consulta" in p.lower() for p in partes):
        partes.append("Sob consulta: sem preço na tabela")
    return "; ".join(partes)


def _observacao(linha: Linha) -> str:
    extras = [a.motivo for a in linha.alertas if a.nivel == INFO]
    bits = [b for b in (linha.observacao, *extras) if b]
    if linha.status == "indisponível" and not any("indisponível" in b.lower() or "não oferecid" in b.lower() for b in bits):
        bits.append("Variação indisponível: o PDF marca esta combinação com traço.")
    if linha.preco_promo is not None:
        vigencia = linha.promo_ate or "data não informada"
        promo = (
            f"Preço-base {_br(linha.preco)}. "
            f"Promoção {_br(linha.preco_promo)} com vigência até {vigencia}, "
            f"válida para pedidos até essa data. "
            f"Depois de {vigencia} volta a valer o preço-base {_br(linha.preco)}."
        )
        if not any("vigência até" in b for b in bits):
            bits.append(promo)
    if linha.preco_impresso is not None and linha.status == "ativo":
        bits.append(f"Corrigido pela errata (impresso: {_br(linha.preco_impresso)}).")
    # dedup preservando ordem
    vistos, saida = set(), []
    for b in bits:
        if b not in vistos:
            vistos.add(b)
            saida.append(b)
    return "; ".join(saida)


def _br(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _data_br(iso_ou_br: str) -> str:
    t = (iso_ou_br or "").strip()
    if len(t) == 10 and t[4] == "-":
        a, m, d = t.split("-")
        return f"{d}/{m}/{a}"
    return t


def _preparar_folha(ws, ultima_col: int) -> None:
    ws.sheet_view.showGridLines = False
    ws.sheet_view.showRowColHeaders = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_margins = PageMargins(left=0.5, right=0.5, top=0.6, bottom=0.6)
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = "1:6"
    ws.oddHeader.left.text = "Novo Ambiente"
    ws.oddFooter.right.text = "Página &P de &N"
    for col in range(1, ultima_col + 1):
        for row in range(1, 5):
            ws.cell(row=row, column=col).fill = FILL_BRANCO


def _marca(ws, ultima_col: int, titulo: str, subtitulo: str, nota: str) -> None:
    """Cabeçalho institucional: logo, título, faixa vermelha."""
    ws.merge_cells(start_row=1, start_column=1, end_row=3, end_column=1)
    logo = ws.cell(row=1, column=1, value="NOVO\nAMBI\nENTE")
    logo.font = FONTE_LOGO
    logo.fill = FILL_PRETO
    logo.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in (1, 2, 3):
        ws.cell(row=r, column=1).fill = FILL_PRETO
        ws.row_dimensions[r].height = 20

    ws.merge_cells(start_row=1, start_column=2, end_row=1, end_column=ultima_col)
    t = ws.cell(row=1, column=2, value=titulo)
    t.font = FONTE_TITULO
    t.alignment = Alignment(vertical="center")

    ws.merge_cells(start_row=2, start_column=2, end_row=2, end_column=ultima_col)
    s = ws.cell(row=2, column=2, value=subtitulo)
    s.font = FONTE_SUB
    s.alignment = Alignment(vertical="center")

    ws.merge_cells(start_row=3, start_column=2, end_row=3, end_column=ultima_col)
    n = ws.cell(row=3, column=2, value=nota)
    n.font = FONTE_NOTA
    n.alignment = Alignment(vertical="center")

    ws.row_dimensions[4].height = 3
    for c in range(1, ultima_col + 1):
        ws.cell(row=4, column=c).fill = FILL_VERMELHO
    ws.row_dimensions[5].height = 10


def _cabecalho_tabela(ws, colunas: list[tuple[str, int]], linha: int) -> None:
    for i, (nome, largura) in enumerate(colunas, 1):
        c = ws.cell(row=linha, column=i, value=nome)
        c.font = FONTE_CAB
        c.fill = FILL_CAB
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.row_dimensions[linha].height = 22


def gerar(caminho: str, linhas: list[Linha], meta: dict, notas: dict, log: list[list],
          comparacao: "cp.Comparacao | None" = None) -> None:
    wb = Workbook()
    wb.calculation.calcMode = "auto"
    wb.calculation.fullCalcOnLoad = True

    fornecedor = meta.get("fornecedor") or "Fornecedor"
    numero = meta.get("tabela_numero") or ""
    vigencia = _data_br(str(meta.get("vigencia_inicio") or ""))
    titulo = f"TABELA DE PREÇOS Nº {numero} · {fornecedor}".strip(" ·")
    subtitulo = f"Vigência a partir de {vigencia} · preços em R$ por unidade, sem IPI" if vigencia else "Preços em R$ por unidade, sem IPI"
    nota = "Protótipo do case prático · dados fictícios do fornecedor"

    _aba_resumo(wb, linhas, meta, titulo, subtitulo, nota)
    _aba_itens(wb, linhas, titulo, subtitulo, nota)
    _aba_revisao(wb, linhas, titulo, subtitulo, nota)
    if comparacao is not None:
        _aba_mudancas(wb, comparacao, titulo, subtitulo, nota)
    _aba_condicoes(wb, meta, notas, titulo, subtitulo, nota)
    _aba_log(wb, log, titulo, subtitulo, nota)

    # Resumo na frente, como na planilha de referência
    ordem = [ABA_RESUMO, ABA_ITENS, "Revisão"]
    if comparacao is not None:
        ordem.append("Mudanças")
    ordem += [ABA_CONDICOES, "Log"]
    for i, nome in enumerate(ordem):
        wb.move_sheet(nome, offset=i - wb.sheetnames.index(nome))

    wb.save(caminho)


def _aba_resumo(wb, linhas, meta, titulo, subtitulo, nota) -> None:
    ws = wb.active
    ws.title = ABA_RESUMO
    _preparar_folha(ws, 4)
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 42
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 62
    _marca(ws, 4, titulo, subtitulo, nota)

    n = len(linhas)
    fim = PRIMEIRA_LINHA + n - 1
    faixa_cod = f"Itens!$A${PRIMEIRA_LINHA}:$A${fim}"
    faixa_preco = f"Itens!$D${PRIMEIRA_LINHA}:$D${fim}"
    faixa_conf = f"Itens!$I${PRIMEIRA_LINHA}:$I${fim}"
    faixa_orig = f"Itens!$J${PRIMEIRA_LINHA}:$J${fim}"
    faixa_pag = f"Itens!$K${PRIMEIRA_LINHA}:$K${fim}"

    ws.cell(row=6, column=2, value="Visão geral").font = FONTE_SECAO

    kpis = [
        (7, "Variações (linhas)", f"=COUNTA({faixa_cod})", None, FONTE_KPI),
        (8, "Produtos (códigos distintos)", f'=SUMPRODUCT(({faixa_cod}<>"")/COUNTIF({faixa_cod},{faixa_cod}&""))', None, FONTE_CEL),
        (9, "Para conferir", f'=COUNTIF({faixa_conf},"?*")', "Linhas em ocre na aba Itens. Filtre a coluna Conferir.", FONTE_KPI_OCRE),
        (10, "Lidas por IA (página escaneada)", f'=COUNTIF({faixa_orig},"IA (imagem)")', "Toda linha lida por IA vai para a conferência.", FONTE_CEL),
        (11, "Sem preço (sob consulta)", f'=COUNTIF({faixa_preco},"sob consulta")', None, FONTE_CEL),
        (12, "Preço médio por variação (R$)", f"=AVERAGE({faixa_preco})", "Ignora sob consulta e indisponível.", FONTE_CEL),
    ]
    for r, rotulo, formula, dica, fonte_valor in kpis:
        ws.row_dimensions[r].height = 24
        ws.cell(row=r, column=2, value=rotulo).font = Font(name="Arial", size=11, color=APOIO)
        cel = ws.cell(row=r, column=3, value=formula)
        cel.font = fonte_valor
        cel.alignment = Alignment(horizontal="left", vertical="center")
        if r == 12:
            cel.number_format = "#,##0.00"
        if dica:
            ws.cell(row=r, column=4, value=dica).font = FONTE_NOTA

    ws.cell(row=14, column=2, value="Linhas por página").font = FONTE_SECAO
    paginas = [
        (15, 1, "Capa: condições gerais, sem produtos"),
        (16, 2, None),
        (17, 3, None),
        (18, 4, "Inclui a errata, aplicada sobre os valores impressos"),
        (19, 5, "Página escaneada, lida por IA"),
    ]
    for r, pag, dica in paginas:
        ws.cell(row=r, column=2, value=f"Página {pag}").font = Font(name="Arial", size=11, color=APOIO)
        cel = ws.cell(row=r, column=3, value=f"=COUNTIF({faixa_pag},{pag})")
        cel.font = FONTE_CEL
        if dica:
            ws.cell(row=r, column=4, value=dica).font = FONTE_NOTA

    ws.cell(row=21, column=2, value="Como ler").font = FONTE_SECAO
    ws.merge_cells("B22:C22")
    ocre = ws.cell(row=22, column=2, value="Linha em ocre")
    ocre.font = Font(name="Arial", size=10, bold=True, color=OCRE_TEXTO)
    ocre.fill = FILL_OCRE
    ws.cell(row=22, column=3).fill = FILL_OCRE
    ws.cell(row=22, column=4, value="Precisa de conferência humana; o motivo está na coluna Conferir.").font = Font(name="Arial", size=9, color=APOIO)

    ws.merge_cells("B23:C23")
    ws.cell(row=23, column=2, value="Origem: Texto do PDF").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=23, column=4, value="Lido por regras a partir do texto do PDF.").font = Font(name="Arial", size=9, color=APOIO)

    ws.merge_cells("B24:C24")
    ws.cell(row=24, column=2, value="Origem: IA (imagem)").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=24, column=4, value="Lido por IA a partir da imagem da página escaneada.").font = Font(name="Arial", size=9, color=APOIO)

    ws.merge_cells("B25:C25")
    ws.cell(row=25, column=2, value="Observação").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=25, column=4, value="Errata aplicada, promoções, saída de linha.").font = Font(name="Arial", size=9, color=APOIO)

    # metadados usados pelo diff da tabela seguinte
    ws.cell(row=27, column=2, value="Fornecedor").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=27, column=3, value=meta.get("fornecedor"))
    ws.cell(row=28, column=2, value="Tabela nº").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=28, column=3, value=meta.get("tabela_numero"))
    ws.cell(row=29, column=2, value="Substitui").font = Font(name="Arial", size=10, bold=True, color=PRETO)
    ws.cell(row=29, column=3, value=meta.get("substitui"))


def _aba_itens(wb, linhas, titulo, subtitulo, nota) -> None:
    ws = wb.create_sheet(ABA_ITENS)
    cols = [("Código", 12), ("Produto", 26), ("Variação", 34), ("Preço (R$)", 13),
            ("Configuração", 22), ("Acabamento / tecido", 20), ("Medidas (cm)", 15),
            ("Observação", 44), ("Conferir", 50), ("Origem", 14), ("Página", 8),
            ("Status", 14)]
    _preparar_folha(ws, len(cols))
    _marca(ws, len(cols), titulo, subtitulo, nota)
    _cabecalho_tabela(ws, cols, CABECALHO_ITENS)

    for i, l in enumerate(linhas):
        r = PRIMEIRA_LINHA + i
        conferir = _conferir(l)
        valores = [
            l.codigo, l.produto, l.variacao, _preco_celula(l),
            l.modelo, l.acabamento or l.revestimento or l.rotulo, l.medidas,
            _observacao(l), conferir or None, _origem(l), l.pagina, l.status,
        ]
        ocre = bool(conferir)
        for c, v in enumerate(valores, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.alignment = Alignment(vertical="center", wrap_text=c in (8, 9))
            if ocre:
                cell.fill = FILL_OCRE
                cell.font = FONTE_OCRE if c in (4, 9) else Font(name="Courier New" if c == 1 else "Arial", size=10, color=OCRE_TEXTO)
            else:
                cell.font = FONTE_CODIGO if c == 1 else (FONTE_CEL if c <= 4 else FONTE_CEL_APOIO)
            if c == 4 and isinstance(v, (int, float)):
                cell.number_format = MOEDA
        obs = str(valores[7] or "")
        ws.row_dimensions[r].height = 36 if len(obs) > 80 else 18

    fim = PRIMEIRA_LINHA + len(linhas) - 1
    ws.freeze_panes = "B7"
    ws.auto_filter.ref = f"A{CABECALHO_ITENS}:{get_column_letter(len(cols))}{fim}"
    ws.auto_filter.add_sort_condition(f"A{PRIMEIRA_LINHA}:A{fim}")
    ws.oddHeader.center.text = titulo


def _aba_revisao(wb, linhas, titulo, subtitulo, nota) -> None:
    ws = wb.create_sheet("Revisão")
    cols = [("Nível", 12), ("Código", 12), ("Produto", 24), ("Variação", 36),
            ("Valor lido", 14), ("Motivo", 58), ("Sugestão", 46), ("Página", 8),
            ("Decisão", 14), ("Valor final (R$)", 14), ("Responsável", 14)]
    _preparar_folha(ws, len(cols))
    _marca(ws, len(cols), titulo, subtitulo, nota)
    _cabecalho_tabela(ws, cols, CABECALHO_ITENS)

    ordem = {REVISAR: 0, CONFERIR: 1}
    pend = [(l, a) for l in linhas for a in l.alertas if a.nivel in ordem]
    # sob consulta entra na fila visual da aba Itens; aqui ficam os alertas formais
    pend.sort(key=lambda p: (ordem[p[1].nivel], p[0].pagina, p[0].codigo))
    dv = DataValidation(type="list", formula1='"Aprovar,Corrigir,Rejeitar"', allow_blank=True)
    ws.add_data_validation(dv)

    for i, (l, a) in enumerate(pend):
        r = PRIMEIRA_LINHA + i
        vals = [a.nivel, l.codigo, l.produto, l.variacao, l.preco_texto, a.motivo, a.sugestao, l.pagina]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.font = FONTE_CODIGO if c == 2 else FONTE_CEL
            cell.fill = FILL_OCRE
        ws.cell(row=r, column=10).number_format = MOEDA
        dv.add(f"I{r}")
        ws.row_dimensions[r].height = 32

    fim = max(PRIMEIRA_LINHA + len(pend) - 1, CABECALHO_ITENS)
    ws.freeze_panes = "A7"
    ws.auto_filter.ref = f"A{CABECALHO_ITENS}:{get_column_letter(len(cols))}{fim}"


def _aba_condicoes(wb, meta, notas, titulo, subtitulo, nota) -> None:
    ws = wb.create_sheet(ABA_CONDICOES)
    _preparar_folha(ws, 2)
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 100
    _marca(ws, 2, titulo, subtitulo, nota)

    ws.cell(row=6, column=2, value="Condições gerais da tabela").font = FONTE_SECAO
    r = 7
    conds = notas.get("condicoes", [])
    if conds:
        for i, c in enumerate(conds, 1):
            ws.cell(row=r, column=1, value=f"{i}.").font = Font(name="Arial", size=10, color=MUTED)
            pct = f" ({c['percentual']}%)" if c.get("percentual") is not None else ""
            cel = ws.cell(row=r, column=2, value=c["descricao"] + pct)
            cel.font = FONTE_CEL
            cel.alignment = Alignment(wrap_text=True)
            r += 1
    r += 1
    ws.cell(row=r, column=2, value="Grades de tecido").font = FONTE_SECAO
    r += 1
    for g in notas.get("grades", []):
        ws.cell(row=r, column=1, value=g["grade"]).font = Font(name="Arial", size=10, bold=True, color=PRETO)
        ws.cell(row=r, column=2, value=g["descricao"]).font = FONTE_CEL
        r += 1

    r += 1
    ws.cell(row=r, column=2, value="Identificação").font = FONTE_SECAO
    r += 1
    for rot, chave in (("Fornecedor", "fornecedor"), ("Tabela nº", "tabela_numero"),
                       ("Vigência a partir de", "vigencia_inicio"), ("Substitui", "substitui")):
        ws.cell(row=r, column=1, value=rot).font = Font(name="Arial", size=10, bold=True, color=PRETO)
        ws.cell(row=r, column=2, value=meta.get(chave)).font = FONTE_CEL
        r += 1


def _aba_log(wb, log, titulo, subtitulo, nota) -> None:
    ws = wb.create_sheet("Log")
    cols = [("Etapa", 26), ("Método", 34), ("Detalhe", 60), ("IA?", 8), ("Tempo (s)", 10)]
    _preparar_folha(ws, len(cols))
    _marca(ws, len(cols), titulo, subtitulo, nota)
    _cabecalho_tabela(ws, cols, CABECALHO_ITENS)
    for i, row in enumerate(log):
        r = PRIMEIRA_LINHA + i
        for c, v in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = FONTE_CEL
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "A7"


def _aba_mudancas(wb, comp: "cp.Comparacao", titulo, subtitulo, nota) -> None:
    ws = wb.create_sheet("Mudanças")
    cols = [("Situação", 18), ("Código", 12), ("Produto", 22), ("Variação", 36),
            ("Preço anterior (R$)", 15), ("Preço novo (R$)", 15), ("Δ (R$)", 12), ("Δ %", 9),
            ("Status anterior", 14), ("Status novo", 14), ("Observação", 60)]
    _preparar_folha(ws, len(cols))
    _marca(ws, len(cols), titulo, subtitulo, nota)
    _cabecalho_tabela(ws, cols, CABECALHO_ITENS)

    r = PRIMEIRA_LINHA
    for m in comp.mudancas:
        if m.situacao == cp.IGUAL:
            continue
        pct = m.delta_pct
        valores = [m.situacao, m.codigo, m.produto, m.variacao, m.preco_antes, m.preco_depois,
                   m.delta, pct / 100 if pct is not None else None,
                   m.status_antes, m.status_depois, m.observacao]
        for c, v in enumerate(valores, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = FONTE_CODIGO if c == 2 else FONTE_CEL
            cell.alignment = Alignment(wrap_text=c == 11, vertical="top")
            cell.fill = FILL_OCRE
        for c in (5, 6, 7):
            ws.cell(row=r, column=c).number_format = MOEDA
        ws.cell(row=r, column=8).number_format = PORCENTO
        r += 1

    fim = max(r - 1, CABECALHO_ITENS)
    ws.freeze_panes = "A7"
    ws.auto_filter.ref = f"A{CABECALHO_ITENS}:{get_column_letter(len(cols))}{fim}"

    r += 1
    ws.cell(row=r, column=1, value="Resumo").font = FONTE_SECAO
    r += 1
    for rotulo, valor in (("Comparado com", comp.anterior.caminho),
                          ("Tabela anterior nº", comp.anterior.metadados.get("tabela_numero")),
                          ("Itens na tabela anterior", len(comp.anterior.itens)),
                          ("Situação", comp.resumo())):
        ws.cell(row=r, column=1, value=rotulo).font = Font(name="Arial", size=10, bold=True, color=PRETO)
        ws.cell(row=r, column=2, value=valor).alignment = Alignment(wrap_text=True)
        r += 1
    for aviso in comp.avisos:
        ws.cell(row=r, column=1, value="Atenção").font = Font(name="Arial", size=10, bold=True, color=OCRE_TEXTO)
        c = ws.cell(row=r, column=2, value=aviso)
        c.alignment = Alignment(wrap_text=True)
        c.fill = FILL_OCRE
        r += 1
