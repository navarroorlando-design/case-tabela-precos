"""Testes do diff contra a tabela anterior.

A "tabela anterior" é fabricada a partir da extração real: aplica-se um reajuste de 8%
para trás em todos os preços e planta-se um caso de cada situação que o diff precisa achar.
Assim o teste roda offline e não depende de um segundo PDF.

Os casos são indicados por (código, rótulo impresso) e resolvidos para a chave real
(código + variação) a partir da própria extração — a variação carrega modelo e legenda
da grade ("2 lugares · Grade 1 (Linho misto e algodão)"), que não convém escrever à mão.

Rodar:  python tests/test_comparacao.py     (ou: pytest tests/)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from extrair import processar  # noqa: E402
from extrator import comparacao as cp  # noqa: E402

REAJUSTE = 0.08  # o fornecedor subiu 8%: tabela anterior = atual / 1,08

# Casos plantados, por (código, rótulo impresso)
FORA_DO_REAJUSTE = ("PER-01", "Grade 1")   # subiu 60% -> REVISAR
POUCO_ACIMA = ("ING-01", "Grade 3")        # subiu 15% -> CONFERIR
NO_REAJUSTE = ("ARO-01", "Grade 1")        # subiu 8% certinho -> só INFO
MUDOU_STATUS = ("IPE-01", "Grade 4")       # era "sob consulta", agora tem preço
RENOMEADA = ("QUA-45", "Mármore branco")   # na anterior chamava-se "Mármore Carrara"
NOME_ANTIGO = "Mármore Carrara"

# Item que existia na tabela anterior e sumiu da nova
SO_NA_ANTERIOR = ("SEI-02", "Redondo · Ø 70 · Grade 5 (descontinuada)")


def _extrair(destino: Path, anterior: str | None = None) -> list:
    return processar(str(RAIZ / "input" / "tabela.pdf"), str(destino), anterior=anterior)


def _chaves(linhas: list) -> dict[tuple[str, str], str]:
    """(código, rótulo) -> variação, como a planilha grava."""
    return {(l.codigo, l.rotulo): l.variacao for l in linhas}


def _chave_real(chaves: dict, caso: tuple[str, str]) -> tuple[str, str]:
    """(código, rótulo) -> (código, variação): a chave que o diff usa."""
    return (caso[0], chaves[caso])


def _fabricar_anterior(linhas: list, atual: Path, destino: Path) -> None:
    """Gera a planilha 'do mês passado' a partir da atual, com os casos plantados."""
    chaves = _chaves(linhas)
    # chaveado por (código, variação): a variação sozinha se repete entre códigos
    # ("2 lugares · Grade 1 (...)" vale para JAT-01 e PER-01)
    alvo = {_chave_real(chaves, c): nome for c, nome in
            ((FORA_DO_REAJUSTE, "fora"), (POUCO_ACIMA, "pouco"),
             (MUDOU_STATUS, "status"), (RENOMEADA, "renomeada"))}

    wb = load_workbook(atual)
    ws = wb["Itens"] if "Itens" in wb.sheetnames else wb["Preços"]
    linha_cab = next(r for r in range(1, 13)
                     if any(str(c.value or "").strip() == "Código" for c in ws[r]))
    cab = {str(c.value).strip(): c.column for c in ws[linha_cab] if c.value}
    col_cod, col_var = cab["Código"], cab["Variação"]
    col_preco, col_status = cab["Preço (R$)"], cab["Status"]

    for linha in ws.iter_rows(min_row=linha_cab + 1):
        chave = (str(linha[col_cod - 1].value or "").strip(),
                 str(linha[col_var - 1].value or "").strip())
        cel_preco, cel_status = linha[col_preco - 1], linha[col_status - 1]
        caso = alvo.get(chave)

        if caso == "renomeada":
            linha[col_var - 1].value = NOME_ANTIGO   # mesmo preço, outro rótulo
            continue
        if caso == "status":
            cel_preco.value, cel_status.value = None, "sob consulta"
            continue
        if not isinstance(cel_preco.value, (int, float)):
            continue

        divisor = {"fora": 1.60, "pouco": 1.15}.get(caso, 1 + REAJUSTE)
        cel_preco.value = round(cel_preco.value / divisor, 2)

    # item que existia antes e sumiu da tabela nova
    nova = ws.max_row + 1
    ws.cell(row=nova, column=col_cod, value=SO_NA_ANTERIOR[0])
    ws.cell(row=nova, column=col_var, value=SO_NA_ANTERIOR[1])
    ws.cell(row=nova, column=cab["Produto"], value="Pufe Seixo")
    ws.cell(row=nova, column=col_preco, value=2520.0)
    ws.cell(row=nova, column=col_status, value="ativo")

    # a planilha anterior é a tabela nº 26, que a nova declara substituir
    for folha in ("Resumo", "Condições"):
        if folha not in wb.sheetnames:
            continue
        for linha in wb[folha].iter_rows(min_row=1, max_col=3):
            for i, cell in enumerate(linha):
                if str(cell.value or "").strip() == "Tabela nº" and i + 1 < len(linha):
                    linha[i + 1].value = "26"
                    titulo = wb[folha].cell(row=1, column=2)
                    if titulo.value and "Nº 27" in str(titulo.value):
                        titulo.value = str(titulo.value).replace("Nº 27", "Nº 26")
    wb.save(destino)


def _montar(tmp: Path) -> tuple[list, cp.Comparacao, Path]:
    atual, anterior = tmp / "atual.xlsx", tmp / "anterior.xlsx"
    _fabricar_anterior(_extrair(atual), atual, anterior)
    linhas = _extrair(tmp / "nova.xlsx")
    comp = cp.comparar(linhas, cp.ler_planilha(str(anterior)),
                       condicoes=[{"tipo": "reajuste", "descricao": "sem aviso", "percentual": None}],
                       metadados={"substitui": "26"})
    return linhas, comp, anterior


def test_le_a_planilha_anterior():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        atual = tmp / "atual.xlsx"
        _fabricar_anterior(_extrair(atual), atual, tmp / "anterior.xlsx")
        tabela = cp.ler_planilha(str(tmp / "anterior.xlsx"))
        assert len(tabela.itens) == 105, len(tabela.itens)   # 104 + o item só da anterior
        assert tabela.metadados["tabela_numero"] == "26"
        assert tabela.metadados["fornecedor"] == "Oficina Modelo Móveis"
        assert SO_NA_ANTERIOR in tabela.itens


def test_situacoes():
    with tempfile.TemporaryDirectory() as d:
        linhas, comp, _ = _montar(Path(d))
        chaves = _chaves(linhas)
        por_chave = {(m.codigo, m.variacao): m for m in comp.mudancas}

        assert por_chave[SO_NA_ANTERIOR].situacao == cp.REMOVIDO
        assert por_chave[SO_NA_ANTERIOR].preco_antes == 2520.0

        status = por_chave[_chave_real(chaves, MUDOU_STATUS)]
        assert status.situacao == cp.STATUS
        assert (status.status_antes, status.status_depois) == ("sob consulta", "ativo")

        fora = por_chave[_chave_real(chaves, FORA_DO_REAJUSTE)]
        assert fora.situacao == cp.PRECO
        assert round(fora.delta_pct) == 60

        # a variação renomeada entra como RENOMEADO, não como par novo + removido
        renomeada = por_chave[_chave_real(chaves, RENOMEADA)]
        assert renomeada.situacao == cp.RENOMEADO
        assert NOME_ANTIGO in renomeada.observacao
        assert ("QUA-45", NOME_ANTIGO) not in por_chave

        contagem = comp.contagem()
        assert contagem.get(cp.NOVO, 0) == 0
        assert contagem[cp.REMOVIDO] == 1
        assert contagem[cp.RENOMEADO] == 1
        assert contagem[cp.STATUS] == 1


def test_reajuste_de_referencia_e_alertas():
    with tempfile.TemporaryDirectory() as d:
        linhas, comp, _ = _montar(Path(d))
        chaves = _chaves(linhas)

        # sem percentual declarado nas condições, a referência é a mediana observada
        assert comp.origem_referencia == "mediana observada"
        assert abs(comp.referencia_pct - REAJUSTE * 100) < 0.3, comp.referencia_pct

        por_chave = {(l.codigo, l.variacao): l for l in linhas}

        def alertas(caso):
            return por_chave[_chave_real(chaves, caso)].alertas

        assert any(a.nivel == "REVISAR" and "fora do reajuste" in a.motivo
                   for a in alertas(FORA_DO_REAJUSTE)), [a.motivo for a in alertas(FORA_DO_REAJUSTE)]
        assert any(a.nivel == "CONFERIR" and "reajuste" in a.motivo
                   for a in alertas(POUCO_ACIMA)), [a.motivo for a in alertas(POUCO_ACIMA)]

        # reajustado na referência: registrado, mas não vira exceção
        niveis = [a.nivel for a in alertas(NO_REAJUSTE)]
        assert niveis == ["INFO"], [a.motivo for a in alertas(NO_REAJUSTE)]

        # mudança de status pede conferência
        assert any(a.nivel == "CONFERIR" and "Status mudou" in a.motivo
                   for a in alertas(MUDOU_STATUS))

        # sem falsos positivos: só o caso plantado foge do reajuste
        fogem = sorted((l.codigo, l.rotulo) for l in linhas
                       if any("fora do reajuste" in a.motivo for a in l.alertas))
        assert fogem == [FORA_DO_REAJUSTE], fogem


def test_numeracao_de_tabela_incoerente():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        atual = tmp / "atual.xlsx"
        _fabricar_anterior(_extrair(atual), atual, tmp / "anterior.xlsx")
        linhas = _extrair(tmp / "nova.xlsx")
        tabela = cp.ler_planilha(str(tmp / "anterior.xlsx"))

        assert cp.comparar(linhas, tabela, [], {"substitui": "26"}).avisos == []
        errado = cp.comparar(linhas, tabela, [], {"substitui": "25"})
        assert errado.avisos and "nº 25" in errado.avisos[0]


def test_aba_mudancas_na_planilha():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        atual = tmp / "atual.xlsx"
        _fabricar_anterior(_extrair(atual), atual, tmp / "anterior.xlsx")
        saida = tmp / "com_diff.xlsx"
        _extrair(saida, anterior=str(tmp / "anterior.xlsx"))

        wb = load_workbook(saida)
        assert "Mudanças" in wb.sheetnames
        wm = wb["Mudanças"]
        primeira = [wm.cell(row=r, column=1).value for r in range(2, wm.max_row + 1)]
        assert cp.REMOVIDO in primeira and cp.RENOMEADO in primeira
        assert cp.IGUAL not in primeira              # a aba é só do que mudou
        assert "Comparado com" in primeira           # bloco de resumo no fim

        # o diff também aparece no log do processamento
        log = [str(wb["Log"].cell(row=r, column=1).value) for r in range(2, wb["Log"].max_row + 1)]
        assert "Tabela anterior" in log


def test_sem_anterior_nao_cria_aba():
    with tempfile.TemporaryDirectory() as d:
        saida = Path(d) / "sem_diff.xlsx"
        _extrair(saida)
        assert "Mudanças" not in load_workbook(saida).sheetnames


def test_planilha_invalida_como_anterior():
    with tempfile.TemporaryDirectory() as d:
        from openpyxl import Workbook
        vazia = Path(d) / "qualquer.xlsx"
        Workbook().save(vazia)
        try:
            cp.ler_planilha(str(vazia))
        except ValueError as e:
            assert "Itens" in str(e) or "Preços" in str(e)
        else:
            raise AssertionError("deveria recusar planilha sem a aba Preços")

        try:
            cp.ler_planilha(str(Path(d) / "nao_existe.xlsx"))
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("deveria recusar arquivo inexistente")


if __name__ == "__main__":
    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            fn()
            print(f"ok  {nome}")
