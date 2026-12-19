"""Interface local: arrasta o PDF, acompanha a extração, baixa a planilha.

Não há pipeline paralelo aqui. O servidor chama o mesmo `processar()` da linha de comando
e repassa os eventos que ele já emite; a tela mostra o método e o tempo reais de cada passo.

Rodar:
    python -m app.servidor                 # http://127.0.0.1:8000
    python -m app.servidor --porta 9000
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
import threading
import traceback
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from extrair import processar
from extrator.ia import IAIndisponivel

WEB = Path(__file__).resolve().parent / "web"
LIMITE_BYTES = 25 * 1024 * 1024     # PDF de tabela de preços não passa disso
PEDACO = 1024 * 1024

RODANDO, PRONTO, ERRO = "rodando", "pronto", "erro"


@dataclass
class Trabalho:
    id: str
    nome: str
    pasta: Path
    eventos: list[dict] = field(default_factory=list)
    estado: str = RODANDO
    erro: str = ""
    planilha: Path | None = None
    trava: threading.Lock = field(default_factory=threading.Lock)

    def anotar(self, evento: dict) -> None:
        with self.trava:
            self.eventos.append(evento)

    def desde(self, n: int) -> list[dict]:
        with self.trava:
            return self.eventos[n:]


TRABALHOS: dict[str, Trabalho] = {}
TRAVA_GLOBAL = threading.Lock()

app = FastAPI(title="Tabela de preços → planilha", docs_url=None, redoc_url=None)


# ---------------------------------------------------------------- páginas
@app.get("/", response_class=HTMLResponse)
def inicio() -> HTMLResponse:
    return HTMLResponse((WEB / "index.html").read_text(encoding="utf-8"))


app.mount("/estatico", StaticFiles(directory=WEB), name="estatico")


# ---------------------------------------------------------------- upload
@app.post("/api/extrair")
async def extrair(arquivo: UploadFile) -> dict:
    nome = Path(arquivo.filename or "tabela.pdf").name
    if not nome.lower().endswith(".pdf"):
        raise HTTPException(400, "Envie um arquivo PDF.")

    pasta = Path(tempfile.mkdtemp(prefix="case-precos-"))
    destino = pasta / "entrada.pdf"
    tamanho = 0
    with destino.open("wb") as saida:
        while pedaco := await arquivo.read(PEDACO):
            tamanho += len(pedaco)
            if tamanho > LIMITE_BYTES:
                saida.close()
                shutil.rmtree(pasta, ignore_errors=True)
                raise HTTPException(413, f"PDF maior que {LIMITE_BYTES // (1024 * 1024)} MB.")
            saida.write(pedaco)

    if destino.read_bytes()[:5] != b"%PDF-":
        shutil.rmtree(pasta, ignore_errors=True)
        raise HTTPException(400, "O arquivo não parece ser um PDF.")

    trabalho = Trabalho(id=uuid.uuid4().hex[:12], nome=nome, pasta=pasta)
    with TRAVA_GLOBAL:
        TRABALHOS[trabalho.id] = trabalho
    threading.Thread(target=_rodar, args=(trabalho, destino), daemon=True).start()
    return {"trabalho": trabalho.id, "nome": nome}


def _rodar(trabalho: Trabalho, pdf: Path) -> None:
    saida = trabalho.pasta / f"{Path(trabalho.nome).stem}_precos.xlsx"
    try:
        processar(str(pdf), str(saida), ao_vivo=trabalho.anotar)
        trabalho.planilha = saida
        trabalho.estado = PRONTO
    except IAIndisponivel as e:
        trabalho.estado, trabalho.erro = ERRO, str(e)
        trabalho.anotar({"tipo": "erro", "mensagem": str(e), "classe": "sem_chave"})
    except Exception as e:                                  # noqa: BLE001
        traceback.print_exc()
        trabalho.estado = ERRO
        trabalho.erro = f"{type(e).__name__}: {e}"
        trabalho.anotar({"tipo": "erro", "mensagem": trabalho.erro, "classe": "falha"})


# ---------------------------------------------------------------- progresso (SSE)
@app.get("/api/eventos/{id_trabalho}")
async def eventos(id_trabalho: str) -> StreamingResponse:
    trabalho = TRABALHOS.get(id_trabalho)
    if trabalho is None:
        raise HTTPException(404, "Trabalho não encontrado.")

    async def fluxo():
        enviados = 0
        while True:
            novos = trabalho.desde(enviados)
            for evento in novos:
                enviados += 1
                yield f"data: {json.dumps(evento, ensure_ascii=False)}\n\n"
            if trabalho.estado != RODANDO and not trabalho.desde(enviados):
                yield f"data: {json.dumps({'tipo': 'encerrado', 'estado': trabalho.estado})}\n\n"
                return
            await asyncio.sleep(0.05)

    return StreamingResponse(fluxo(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- download
@app.get("/api/planilha/{id_trabalho}")
def baixar(id_trabalho: str) -> FileResponse:
    trabalho = TRABALHOS.get(id_trabalho)
    if trabalho is None:
        raise HTTPException(404, "Trabalho não encontrado.")
    if trabalho.estado != PRONTO or trabalho.planilha is None:
        raise HTTPException(409, trabalho.erro or "A extração ainda não terminou.")
    return FileResponse(
        trabalho.planilha, filename=trabalho.planilha.name,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------- CLI
def main() -> int:
    import uvicorn

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    print(f"Interface em http://{a.host}:{a.porta}")
    uvicorn.run(app, host=a.host, port=a.porta, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
