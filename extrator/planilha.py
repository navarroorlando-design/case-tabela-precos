"""Geração da planilha final (openpyxl)."""
from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from . import comparacao as cp
from .modelo import CONFERIR, INFO, REVISAR, Linha

MOEDA = '"R$" #,##0.00'
PORCENTO = '+0.0%;-0.0%;0.0%'
COR_CAB = PatternFill("solid", start_color="1F4E4A")
COR_NIVEL = {
    REVISAR: PatternFill("solid", start_color="F8D7DA"),
    CONFERIR: PatternFill("solid", start_color="FFF3CD"),
    INFO: PatternFill("solid", start_color="E8F1F8"),
}
FONTE_CAB = Font(bold=True, color="FFFFFF")
COR_SITUACAO = {
    cp.REMOVIDO: PatternFill("solid", start_color="F8D7DA"),
    cp.NOVO: PatternFill("solid", start_color="D1E7DD"),
    cp.RENOMEADO: PatternFill("solid", start_color="FFF3CD"),
    cp.STATUS: PatternFill("solid", start_color="FFF3CD"),
    cp.PRECO: PatternFill("solid", start_color="E8F1F8"),
}


def _cabecalho(ws, colunas: list[tuple[str, int]]) -> None:
    for i, (nome, largura) in enumerate(colunas, 1):
        c = ws.cell(row=1, column=i, value=nome)
        c.font, c.fill = FONTE_CAB, COR_CAB
        c.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.row_dimensions[1].height = 30
    ws.freeze_panes = "A2"


def gerar(caminho: str, linhas: list[Linha], meta: dict, notas: dict, log: list[list],
          comparacao: "cp.Comparacao | None" = None) -> None:
    wb = Workbook()

    # ---------------- aba 1: preços (uma linha por variação)
    ws = wb.active
    ws.title = "Preços"
    cols = [("Código", 10), ("Produto", 24), ("Variação", 44), ("Preço (R$)", 13), ("Status", 13),
            ("Preço promocional (R$)", 14), ("Promo válida até", 12), ("Modelo / configuração", 22),
            ("Acabamento", 16), ("Revestimento", 32), ("Medidas (cm)", 16), ("Categoria", 20),
            ("Descrição", 34), ("Preço impresso antes da errata (R$)", 15), ("Texto impresso", 14),
            ("Página", 7), ("Origem", 13), ("Revisão", 10), ("Observações", 60)]
    _cabecalho(ws, cols)
    for r, l in enumerate(linhas, 2):
        valores = [l.codigo, l.produto, l.variacao, l.preco, l.status, l.preco_promo, l.promo_ate,
                   l.modelo, l.acabamento, l.revestimento, l.medidas, l.secao, l.descricao,
                   l.preco_impresso, l.preco_texto, l.pagina, l.origem, l.nivel,
                   "; ".join([l.observacao] * bool(l.observacao) + [a.motivo for a in l.alertas])]
        for c, v in enumerate(valores, 1):
            ws.cell(row=r, column=c, value=v)
        for c in (4, 6, 14):
            ws.cell(row=r, column=c).number_format = MOEDA
        if l.nivel in COR_NIVEL:
            ws.cell(row=r, column=18).fill = COR_NIVEL[l.nivel]
    ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(linhas) + 1}"

    # ---------------- aba 2: fila de revisão (só exceções)
    wr = wb.create_sheet("Revisão")
    cols_r = [("Nível", 10), ("Código", 10), ("Produto", 22), ("Variação", 36), ("Valor lido", 14),
              ("Motivo", 58), ("Sugestão", 46), ("Página", 7), ("Decisão", 14), ("Valor final (R$)", 14),
              ("Responsável", 14)]
    _cabecalho(wr, cols_r)
    ordem = {REVISAR: 0, CONFERIR: 1}
    pend = [(l, a) for l in linhas for a in l.alertas if a.nivel in ordem]
    pend.sort(key=lambda p: (ordem[p[1].nivel], p[0].pagina, p[0].codigo))
    dv = DataValidation(type="list", formula1='"Aprovar,Corrigir,Rejeitar"', allow_blank=True)
    wr.add_data_validation(dv)
    for r, (l, a) in enumerate(pend, 2):
        vals = [a.nivel, l.codigo, l.produto, l.variacao, l.preco_texto, a.motivo, a.sugestao, l.pagina]
        for c, v in enumerate(vals, 1):
            cell = wr.cell(row=r, column=c, value=v)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        wr.cell(row=r, column=1).fill = COR_NIVEL[a.nivel]
        wr.cell(row=r, column=10).number_format = MOEDA
        dv.add(f"I{r}")

    # ---------------- aba 3: mudanças desde a tabela anterior (só quando há com o que comparar)
    if comparacao is not None:
        _aba_mudancas(wb, comparacao)

    # ---------------- aba 4: condições e metadados
    wc = wb.create_sheet("Condições")
    _cabecalho(wc, [("Campo", 28), ("Valor", 90)])
    r = 2
    for k, rot in (("fornecedor", "Fornecedor"), ("tabela_numero", "Tabela nº"),
                   ("vigencia_inicio", "Vigência a partir de"), ("substitui", "Substitui")):
        wc.cell(row=r, column=1, value=rot).font = Font(bold=True)
        wc.cell(row=r, column=2, value=meta.get(k))
        r += 1
    r += 1
    wc.cell(row=r, column=1, value="Grades de revestimento").font = Font(bold=True, size=12)
    r += 1
    for g in notas.get("grades", []):
        wc.cell(row=r, column=1, value=g["grade"])
        wc.cell(row=r, column=2, value=g["descricao"])
        r += 1
    r += 1
    wc.cell(row=r, column=1, value="Condições comerciais").font = Font(bold=True, size=12)
    r += 1
    for c in notas.get("condicoes", []):
        wc.cell(row=r, column=1, value=c["tipo"])
        pct = f" ({c['percentual']}%)" if c.get("percentual") is not None else ""
        wc.cell(row=r, column=2, value=c["descricao"] + pct).alignment = Alignment(wrap_text=True)
        r += 1

    # ---------------- aba 5: log do processamento (custo e método por página)
    wl = wb.create_sheet("Log")
    _cabecalho(wl, [("Etapa", 26), ("Método", 34), ("Detalhe", 60), ("IA?", 8), ("Tempo (s)", 10)])
    for r, row in enumerate(log, 2):
        for c, v in enumerate(row, 1):
            wl.cell(row=r, column=c, value=v)

    wb.save(caminho)


# ---------------------------------------------------------------- aba de mudanças
def _aba_mudancas(wb, comp: "cp.Comparacao") -> None:
    """O que entrou, o que saiu e o que mudou de preço desde a tabela anterior.

    As linhas 'igual' ficam de fora: a aba existe para o que precisa de atenção.
    """
    wm = wb.create_sheet("Mudanças")
    cols = [("Situação", 18), ("Código", 10), ("Produto", 22), ("Variação", 36),
            ("Preço anterior (R$)", 15), ("Preço novo (R$)", 15), ("Δ (R$)", 12), ("Δ %", 9),
            ("Status anterior", 14), ("Status novo", 14), ("Observação", 60)]
    _cabecalho(wm, cols)

    r = 2
    for m in comp.mudancas:
        if m.situacao == cp.IGUAL:
            continue
        pct = m.delta_pct
        valores = [m.situacao, m.codigo, m.produto, m.variacao, m.preco_antes, m.preco_depois,
                   m.delta, pct / 100 if pct is not None else None,
                   m.status_antes, m.status_depois, m.observacao]
        for c, v in enumerate(valores, 1):
            cell = wm.cell(row=r, column=c, value=v)
            if c == 11:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        for c in (5, 6, 7):
            wm.cell(row=r, column=c).number_format = MOEDA
        wm.cell(row=r, column=8).number_format = PORCENTO
        if m.situacao in COR_SITUACAO:
            wm.cell(row=r, column=1).fill = COR_SITUACAO[m.situacao]
        r += 1

    fim_tabela = r - 1
    wm.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(fim_tabela, 1)}"

    r += 1
    wm.cell(row=r, column=1, value="Resumo").font = Font(bold=True, size=12)
    r += 1
    for rotulo, valor in (("Comparado com", comp.anterior.caminho),
                          ("Tabela anterior nº", comp.anterior.metadados.get("tabela_numero")),
                          ("Itens na tabela anterior", len(comp.anterior.itens)),
                          ("Situação", comp.resumo())):
        wm.cell(row=r, column=1, value=rotulo).font = Font(bold=True)
        wm.cell(row=r, column=2, value=valor).alignment = Alignment(wrap_text=True)
        r += 1
    for aviso in comp.avisos:
        wm.cell(row=r, column=1, value="Atenção").font = Font(bold=True)
        c = wm.cell(row=r, column=2, value=aviso)
        c.alignment = Alignment(wrap_text=True)
        c.fill = COR_NIVEL[REVISAR]
        r += 1
