"""Regressão: a chave do cache de IA não pode depender da versão do pypdf.

A primeira versão hasheava os bytes *decodificados* da imagem (`page.images[i].data`).
Decodificar /DCTDecode e /ASCII85Decode dá resultados diferentes entre versões do pypdf,
então o cache entregue junto com o projeto deixava de ser encontrado e o programa pedia
uma chave de API para refazer um trabalho que já estava pago. A chave passou a usar os
bytes do stream como estão gravados no arquivo.

Rodar:  python tests/test_cache.py     (ou: pytest tests/)
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from extrator.ia import CACHE_DIR, ClienteIA, _hash_da_pagina  # noqa: E402

PDF = RAIZ / "input" / "tabela.pdf"
PAGINA_ESCANEADA = 5


def test_hash_usa_bytes_brutos_do_stream():
    from pypdf import PdfReader

    bruto = _hash_da_pagina(str(PDF), PAGINA_ESCANEADA)
    assert bruto, "não achou stream de imagem na página escaneada"

    pagina = PdfReader(str(PDF)).pages[PAGINA_ESCANEADA - 1]
    decodificado = b"".join(img.data for img in pagina.images)
    assert bruto != decodificado, "a chave voltou a usar os bytes decodificados"

    # os bytes brutos estão literalmente dentro do arquivo; os decodificados, não
    assert bruto in PDF.read_bytes()


def test_hash_estavel_entre_chamadas():
    a = _hash_da_pagina(str(PDF), PAGINA_ESCANEADA)
    b = _hash_da_pagina(str(PDF), PAGINA_ESCANEADA)
    assert a == b


def test_cache_entregue_corresponde_a_pagina():
    """O arquivo de cache versionado tem que ser encontrado sem chave de API."""
    conteudo = _hash_da_pagina(str(PDF), PAGINA_ESCANEADA)
    chave = hashlib.sha256(b"visao" + b"\0" + conteudo).hexdigest()[:16]
    esperado = CACHE_DIR / f"visao_{chave}.json"
    assert esperado.exists(), (
        f"cache de visão não encontrado para a página {PAGINA_ESCANEADA}: esperado {esperado.name}; "
        f"existe: {sorted(p.name for p in CACHE_DIR.glob('visao_*.json'))}")


def test_cliente_acha_o_cache_sem_api_key():
    cliente = ClienteIA(usar_cache=True, api_key=None)
    resp = cliente.ler_pagina_escaneada(str(PDF), PAGINA_ESCANEADA, lambda _: [])
    assert resp["itens"], "resposta de visão vazia"
    assert cliente.chamadas[-1].fonte == "cache"


if __name__ == "__main__":
    for nome, fn in list(globals().items()):
        if nome.startswith("test_"):
            fn()
            print(f"ok  {nome}")
