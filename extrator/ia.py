"""Camada de IA: só é chamada para o que código não resolve.

1. Visão: páginas sem camada de texto (escaneadas).
2. Notas livres: errata, condições gerais e rodapés escritos em linguagem natural.

Princípios de custo:
  * modelo barato primeiro (Haiku); sobe para o Sonnet só se a validação reprovar;
  * saída estruturada (tool use com JSON Schema): nada de "remontar tabela com regex";
  * cache por hash do conteúdo: a mesma página nunca é paga duas vezes.

Usa HTTP puro (urllib), sem dependência do SDK.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from pypdf import PdfReader, PdfWriter

API_URL = "https://api.anthropic.com/v1/messages"
MODELOS = ["claude-haiku-5-5", "claude-sonnet-5-5"]  # ordem de escalonamento
CACHE_DIR = Path(__file__).resolve().parent.parent / "cache"


@dataclass
class Chamada:
    tarefa: str
    modelo: str
    fonte: str          # "api" | "cache"
    segundos: float
    tentativas: int


class IAIndisponivel(RuntimeError):
    pass


# ---------------------------------------------------------------- esquemas de saída
ESQUEMA_VISAO = {
    "type": "object",
    "properties": {
        "secao": {"type": "string", "description": "Título da página, ex.: 'Lançamentos 2027'"},
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "codigo": {"type": "string"},
                    "produto": {"type": "string"},
                    "descricao": {"type": ["string", "null"]},
                    "modelo": {"type": ["string", "null"], "description": "Configuração/tamanho, se houver"},
                    "medidas": {"type": ["string", "null"]},
                    "precos": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "variacao": {"type": "string", "description": "Rótulo da coluna ou do acabamento, como impresso"},
                                "valor_impresso": {"type": "string", "description": "Exatamente como impresso: '5.290,00', '—', 'sob consulta'"},
                            },
                            "required": ["variacao", "valor_impresso"],
                        },
                    },
                },
                "required": ["codigo", "produto", "precos"],
            },
        },
        "observacoes": {"type": "array", "items": {"type": "string"}},
        "legibilidade": {"type": "string", "enum": ["boa", "media", "ruim"]},
    },
    "required": ["secao", "itens", "legibilidade"],
}

ESQUEMA_NOTAS = {
    "type": "object",
    "properties": {
        "metadados": {
            "type": "object",
            "properties": {
                "fornecedor": {"type": "string"},
                "tabela_numero": {"type": "string"},
                "vigencia_inicio": {"type": "string", "description": "AAAA-MM-DD"},
                "substitui": {"type": ["string", "null"]},
            },
            "required": ["fornecedor", "tabela_numero", "vigencia_inicio"],
        },
        "grades": {
            "type": "array",
            "description": "Legenda de grades de tecido/revestimento, se houver",
            "items": {"type": "object", "properties": {"grade": {"type": "string"}, "descricao": {"type": "string"}},
                      "required": ["grade", "descricao"]},
        },
        "condicoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tipo": {"type": "string", "enum": ["imposto", "frete", "prazo", "pagamento", "desconto",
                                                         "tecido_do_cliente", "medidas", "reajuste", "outro"]},
                    "descricao": {"type": "string"},
                    "percentual": {"type": ["number", "null"]},
                },
                "required": ["tipo", "descricao"],
            },
        },
        "ajustes": {
            "type": "array",
            "description": "Regras que alteram preços ou status de itens específicos",
            "items": {
                "type": "object",
                "properties": {
                    "codigo": {"type": "string"},
                    "variacao_contem": {"type": ["string", "null"],
                                        "description": "Trecho do rótulo da variação afetada; null = todas"},
                    "tipo": {"type": "string", "enum": ["correcao_preco", "promocao", "fim_de_linha"]},
                    "preco": {"type": ["number", "null"], "description": "Novo preço (correção) ou preço promocional"},
                    "valido_ate": {"type": ["string", "null"], "description": "AAAA-MM-DD"},
                    "preco_apos": {"type": ["number", "null"], "description": "Preço que volta a valer depois da promoção"},
                    "texto_original": {"type": "string"},
                },
                "required": ["codigo", "tipo", "texto_original"],
            },
        },
    },
    "required": ["metadados", "condicoes", "ajustes"],
}

PROMPT_VISAO = """Você recebe uma página escaneada de uma tabela de preços de um fornecedor de móveis.
Transcreva TODOS os itens com preço. Regras:
- Copie códigos, nomes e valores EXATAMENTE como impressos (formato brasileiro, ex.: '5.290,00').
- Cada coluna de preço ou cada acabamento listado é uma variação separada.
- Se a célula tiver traço, escreva '—'. Se disser 'sob consulta', escreva isso.
- Não calcule, não corrija e não invente valores. Se algo estiver ilegível, escreva '???'.
- Registre em 'observacoes' notas impressas na página (ex.: 'itens incluídos depois do fechamento')."""

PROMPT_NOTAS = """Você recebe os textos livres de uma tabela de preços de fornecedor de móveis
(condições gerais, erratas, notas de rodapé). As tabelas de preço em si já foram extraídas por código.
Estruture:
- metadados da tabela;
- legenda de grades de tecido/revestimento (se houver);
- condições comerciais;
- ajustes que mudam o preço ou o status de itens específicos: correções de valor impresso,
  promoções (com data-limite e o preço que volta a valer) e itens que saem de linha.
Use apenas os códigos listados em CÓDIGOS EXTRAÍDOS. Não invente nada que não esteja no texto."""



# ---------------------------------------------------------------- hash estável da página
def _hash_da_pagina(caminho_pdf: str, n_pagina: int) -> bytes:
    """Bytes que identificam a página escaneada, estáveis entre versões do pypdf.

    Usa os streams de imagem como estão gravados no arquivo (sem aplicar os filtros
    /DCTDecode, /ASCII85Decode etc.). Decodificar mudaria o resultado a cada versão
    da biblioteca e invalidaria o cache sem que o conteúdo tivesse mudado.
    """
    pagina = PdfReader(caminho_pdf).pages[n_pagina - 1]
    recursos = pagina.get("/Resources") or {}
    xobjs = recursos.get("/XObject") or {}
    brutos = []
    for nome in sorted(xobjs):
        obj = xobjs[nome].get_object()
        bruto = getattr(obj, "_data", None)
        if bruto:
            brutos.append(bruto)
    if brutos:
        return b"".join(brutos)
    # sem XObject acessível: cai para os bytes decodificados (menos estável, mas funciona)
    return b"".join(img.data for img in pagina.images)


# ---------------------------------------------------------------- cliente
class ClienteIA:
    def __init__(self, usar_cache: bool = True, api_key: str | None = None):
        self.usar_cache = usar_cache
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self.chamadas: list[Chamada] = []
        CACHE_DIR.mkdir(exist_ok=True)

    # -- cache por hash do conteúdo de entrada
    def _chave(self, tarefa: str, conteudo: bytes) -> Path:
        h = hashlib.sha256(tarefa.encode() + b"\0" + conteudo).hexdigest()[:16]
        return CACHE_DIR / f"{tarefa}_{h}.json"

    def _executar(self, tarefa: str, conteudo_hash: bytes, montar_mensagem: Callable[[], list],
                  esquema: dict, nome_ferramenta: str, validar: Callable[[dict], list[str]]) -> dict:
        arq = self._chave(tarefa, conteudo_hash)
        if self.usar_cache and arq.exists():
            d = json.loads(arq.read_text(encoding="utf-8"))
            self.chamadas.append(Chamada(tarefa, d.get("modelo", "?"), "cache", 0.0, 0))
            return d["resposta"]

        if not self.api_key:
            raise IAIndisponivel(
                f"A tarefa '{tarefa}' precisa da API e não há resposta em cache.\n"
                "Defina ANTHROPIC_API_KEY (console.anthropic.com) e rode de novo.")

        problemas: list[str] = []
        for tentativa, modelo in enumerate(MODELOS, 1):
            t0 = time.time()
            resposta = self._chamar_api(modelo, montar_mensagem(), esquema, nome_ferramenta)
            problemas = validar(resposta)
            if not problemas:
                self.chamadas.append(Chamada(tarefa, modelo, "api", time.time() - t0, tentativa))
                arq.write_text(json.dumps({"modelo": modelo, "origem": "api", "resposta": resposta},
                                          ensure_ascii=False, indent=2), encoding="utf-8")
                return resposta
        raise RuntimeError(f"IA não produziu saída válida para '{tarefa}': {problemas}")

    def _chamar_api(self, modelo: str, conteudo: list, esquema: dict, nome: str) -> dict:
        corpo = {
            "model": modelo,
            "max_tokens": 4096,
            "tools": [{"name": nome, "description": "Registra a extração estruturada.", "input_schema": esquema}],
            "tool_choice": {"type": "tool", "name": nome},
            "messages": [{"role": "user", "content": conteudo}],
        }
        req = urllib.request.Request(API_URL, data=json.dumps(corpo).encode(), method="POST", headers={
            "x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dados = json.loads(r.read())
        bloco = next(b for b in dados["content"] if b["type"] == "tool_use")
        return bloco["input"]

    # -- tarefa 1: visão em página escaneada
    def ler_pagina_escaneada(self, caminho_pdf: str, n_pagina: int,
                             validar: Callable[[dict], list[str]]) -> dict:
        w = PdfWriter()
        w.add_page(PdfReader(caminho_pdf).pages[n_pagina - 1])
        buf = io.BytesIO()
        w.write(buf)
        pdf_pagina = buf.getvalue()
        conteudo_hash = _hash_da_pagina(caminho_pdf, n_pagina) or pdf_pagina

        def montar():
            return [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                "data": base64.b64encode(pdf_pagina).decode()}},
                {"type": "text", "text": PROMPT_VISAO},
            ]
        return self._executar("visao", conteudo_hash, montar, ESQUEMA_VISAO, "registrar_itens", validar)

    # -- tarefa 2: notas em linguagem natural
    def interpretar_notas(self, notas: str, catalogo: str, validar: Callable[[dict], list[str]]) -> dict:
        entrada = f"{PROMPT_NOTAS}\n\nCÓDIGOS EXTRAÍDOS:\n{catalogo}\n\nTEXTOS LIVRES:\n{notas}"

        def montar():
            return [{"type": "text", "text": entrada}]
        return self._executar("notas", entrada.encode(), montar, ESQUEMA_NOTAS, "registrar_notas", validar)
