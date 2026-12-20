"""Testes da interface local: upload, progresso e download.

Usa o TestClient do FastAPI, então sobe o app de verdade e roda o pipeline de verdade
(a página escaneada vem do cache, sem chamar a API).

Rodar:  python tests/test_servidor.py     (ou: pytest tests/)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import app  # noqa: E402

PDF = RAIZ / "input" / "tabela.pdf"


def _cliente() -> TestClient:
    return TestClient(app)


def _enviar(cliente: TestClient, nome: str = "tabela.pdf", conteudo: bytes | None = None):
    dados = conteudo if conteudo is not None else PDF.read_bytes()
    return cliente.post("/api/extrair",
                        files={"arquivo": (nome, dados, "application/pdf")})


def _eventos(cliente: TestClient, trabalho: str) -> list[dict]:
    with cliente.stream("GET", f"/api/eventos/{trabalho}") as fluxo:
        assert fluxo.status_code == 200
        saida = []
        for linha in fluxo.iter_lines():
            if linha.startswith("data: "):
                saida.append(json.loads(linha[6:]))
        return saida


def test_pagina_inicial_carrega():
    c = _cliente()
    r = c.get("/")
    assert r.status_code == 200
    assert "Arraste a tabela de preços aqui" in r.text
    for estatico in ("/estatico/estilo.css", "/estatico/app.js"):
        assert c.get(estatico).status_code == 200, estatico


def test_fluxo_completo():
    c = _cliente()
    r = _enviar(c)
    assert r.status_code == 200, r.text
    trabalho = r.json()["trabalho"]

    eventos = _eventos(c, trabalho)
    tipos = [e["tipo"] for e in eventos]
    assert tipos[0] == "documento" and eventos[0]["paginas"] == 5
    assert tipos[-1] == "encerrado" and eventos[-1]["estado"] == "pronto"

    etapas = [e for e in eventos if e["tipo"] == "etapa"]
    assert len(etapas) >= 7
    # a triagem aparece: 4 páginas por código, 1 por visão
    por_codigo = [e for e in etapas if e["etapa"].startswith("Página") and e["ia"] == "não"]
    por_ia = [e for e in etapas if e["etapa"].startswith("Página") and e["ia"] == "sim"]
    assert len(por_codigo) == 4 and len(por_ia) == 1
    assert "visão por IA" in por_ia[0]["metodo"]

    fim = next(e for e in eventos if e["tipo"] == "fim")
    assert fim["linhas"] == 104
    assert fim["revisao"] == 9                    # as exceções que sobem para uma pessoa
    assert fim["chamadas_pagas"] == 0             # tudo do cache neste PDF
    assert fim["fornecedor"] == "Oficina Modelo Móveis"


def test_download_entrega_a_planilha(tmp_path):
    c = _cliente()
    trabalho = _enviar(c).json()["trabalho"]
    _eventos(c, trabalho)      # espera terminar

    r = c.get(f"/api/planilha/{trabalho}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml")

    destino = tmp_path / "baixada.xlsx"
    destino.write_bytes(r.content)
    wb = load_workbook(destino)
    assert wb.sheetnames == ["Resumo", "Itens", "Revisão", "Condições", "Log"]
    assert wb["Itens"].max_row == 110          # marca + cabeçalho + 104 linhas


def test_recusa_arquivo_que_nao_e_pdf():
    c = _cliente()
    assert _enviar(c, nome="planilha.xlsx").status_code == 400
    r = _enviar(c, nome="falso.pdf", conteudo=b"isto nao e um pdf")
    assert r.status_code == 400
    assert "PDF" in r.json()["detail"]


def test_trabalho_inexistente():
    c = _cliente()
    assert c.get("/api/eventos/naoexiste").status_code == 404
    assert c.get("/api/planilha/naoexiste").status_code == 404


if __name__ == "__main__":
    import tempfile

    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            if "tmp_path" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
                with tempfile.TemporaryDirectory() as d:
                    fn(Path(d))
            else:
                fn()
            print(f"ok  {nome}")
