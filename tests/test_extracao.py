"""Testes contra um gabarito digitado à mão a partir do PDF (independente do parser).

Rodar:  python tests/test_extracao.py     (ou: pytest tests/)
"""
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from extrair import processar  # noqa: E402

G = ["Grade 1", "Grade 2", "Grade 3", "Grade 4", "Couro"]
ND, SC = "indisponível", "sob consulta"

# preço FINAL esperado (já com errata aplicada; promoção => preço-base)
GRADE = {
    "JAT-01": [9870, 10540, 11620, 12380, 15900],
    "JAT-02": [12950, 1389, 15210, 16240, 20850],   # 1.389 é erro do fornecedor: extraído como está + REVISAR
    "JAT-03": [17480, 18750, 20530, 21920, 28140],
    "CAM-01": [4290, 4580, 5040, ND, 7940],          # couro corrigido pela errata (impresso 7.490)
    "ING-01": [3690, 3940, 4340, 4630, 5950],
    "ING-02": [3150, 3360, 3700, 3950, 5080],
    "ARO-01": [6120, 6540, 7200, 7690, 9880],
    "IPE-01": [5980, 6390, 7040, 7510, SC],
    "IPE-02": [4870, 5200, 5730, 6110, 7860],
    "IPE-03": [6640, 7090, 7810, 8340, 10720],
    "IPE-04": [2380, 2540, 2800, 2990, 3840],
    "PER-01": [8640, 9230, 10170, 10860, 13960],
    "PER-02": [10980, 11730, 12920, 13800, 17730],
    "SEI-01": [1240, 1320, 1460, 1560, 2010],
    "SEI-02": [1690, 1800, 1990, 2120, 2730],
    "JUC-01": [5290, 5640, 6180, ND, 7350],
}
CARDS = {
    ("BAS-180", "Freijó"): 6850, ("BAS-180", "Nogueira"): 7320, ("BAS-180", "Laca off-white"): 6240,
    ("BAS-220", "Freijó"): 8190, ("BAS-220", "Nogueira"): 8760, ("BAS-220", "Laca off-white"): 7450,
    ("SAL-01", "Freijó, tecido Grade 1"): 1890, ("SAL-01", "Freijó, tecido Grade 2"): 2040,
    ("SAL-01", "Freijó, couro"): 2380, ("SAL-01", "Nogueira, tecido Grade 1"): 1990,
    ("SAL-01", "Nogueira, tecido Grade 2"): 2140, ("SAL-01", "Nogueira, couro"): 2480,
    ("QUA-45", "Mármore branco"): 2480, ("QUA-45", "Mármore Marquina"): 2690, ("QUA-45", "Travertino"): 2350,
    ("ALE-65", "Freijó"): 1650, ("ALE-65", "Preto fosco"): 1480,
    ("ALE-75", "Freijó"): 1720, ("ALE-75", "Preto fosco"): 1560,
    ("ARD-160", "Freijó"): 5980, ("ARD-160", "Nogueira"): 6420, ("ARD-160", "Laca colorida"): SC,
    ("CAL-01", "Freijó"): 3780, ("CAL-01", "Travertino"): 4250,
}
PRODUTO = {"JAT-02": "Sofá Jatobá", "JAT-03": "Sofá Jatobá", "IPE-03": "Sofá Ipê", "IPE-04": "Sofá Ipê",
           "SEI-02": "Pufe Seixo", "JUC-01": "Poltrona Juçara", "ALE-75": "Banqueta Alecrim"}


def gabarito() -> dict:
    g = {}
    for cod, vals in GRADE.items():
        for rot, v in zip(G, vals):
            g[(cod, rot)] = v
    g.update(CARDS)
    return g


def _executar():
    saida = Path(tempfile.mkdtemp()) / "t.xlsx"
    return processar(str(RAIZ / "input" / "tabela.pdf"), str(saida))


def test_acuracia_total():
    linhas = _executar()
    obtido = {(l.codigo, l.rotulo): (l.preco if l.status == "ativo" else l.status) for l in linhas}
    esperado = gabarito()
    erros = [(k, esperado.get(k), obtido.get(k)) for k in set(esperado) | set(obtido)
             if esperado.get(k) != obtido.get(k)]
    print(f"Acurácia: {len(esperado) - len(erros)}/{len(esperado)} preços corretos")
    assert not erros, erros
    assert len(linhas) == len(esperado) == 104


def test_produto_herdado_entre_linhas_e_paginas():
    linhas = _executar()
    for l in linhas:
        if l.codigo in PRODUTO:
            assert l.produto == PRODUTO[l.codigo], (l.codigo, l.produto)


def test_armadilhas():
    by = {(l.codigo, l.rotulo): l for l in _executar()}
    jat = by[("JAT-02", "Grade 2")]
    assert jat.nivel == "REVISAR" and "13.890,00" in jat.alertas[0].sugestao
    cam = by[("CAM-01", "Couro")]
    assert cam.preco == 7940 and cam.preco_impresso == 7490 and cam.nivel == "CONFERIR"
    ale = by[("ALE-65", "Freijó")]
    assert ale.preco == 1650 and ale.preco_promo == 1390 and ale.promo_ate == "31/01/2027"
    assert ale.nivel == "INFO"  # confirmada por dois canais: risco no PDF + texto da nota
    assert "Preço-base 1.650,00" in ale.observacao
    assert "vigência até 31/01/2027" in ale.observacao
    assert "volta a valer o preço-base 1.650,00" in ale.observacao
    cam_g4 = by[("CAM-01", "Grade 4")]
    juc_g4 = by[("JUC-01", "Grade 4")]
    assert cam_g4.status == "indisponível" and juc_g4.status == "indisponível"
    assert "indisponível" in cam_g4.observacao and "indisponível" in juc_g4.observacao
    assert "31/03/2027" in by[("QUA-45", "Travertino")].observacao
    revisar = [l for l in by.values() if l.nivel == "REVISAR"]
    assert [(l.codigo, l.rotulo) for l in revisar] == [("JAT-02", "Grade 2")], "sem falsos positivos"


if __name__ == "__main__":
    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            fn()
            print(f"ok  {nome}")
