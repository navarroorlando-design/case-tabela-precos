"""Comparação com a tabela anterior: o que entrou, o que saiu, o que mudou de preço.

Sem IA. A tabela anterior é a própria planilha gerada por este programa no mês passado,
lida de volta pela aba "Preços" (por nome de coluna, não por posição).

A pergunta que isto responde não é "qual o preço?", e sim "o que mudou desde a última
tabela?" — que é o que um reajuste de fornecedor exige conferir. O reajuste de referência
vem das Condições quando o fornecedor declara um percentual; quando não declara (o caso
desta tabela: "preços sujeitos a alteração sem aviso"), usa-se a mediana das variações
observadas. Itens que fogem dessa referência viram exceção na fila de revisão, no mesmo
espírito da regra de "preço fora da curva" de `regras.py`.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from .modelo import CONFERIR, INFO, REVISAR, Linha

# Situações possíveis para uma chave (código + variação)
NOVO = "novo"
REMOVIDO = "removido"
PRECO = "preço alterado"
STATUS = "status alterado"
RENOMEADO = "variação renomeada"
IGUAL = "igual"

# Tolerâncias, em pontos percentuais de desvio em relação ao reajuste de referência
DESVIO_CONFERIR = 5.0
DESVIO_REVISAR = 20.0

ABA_PRECOS = "Itens"
ABA_PRECOS_LEGADO = "Preços"
ABA_CONDICOES = "Condições"
ABA_RESUMO = "Resumo"


@dataclass
class ItemAnterior:
    codigo: str
    produto: str
    variacao: str
    preco: float | None
    status: str
    pagina: int | None = None


@dataclass
class TabelaAnterior:
    caminho: str
    itens: dict[tuple[str, str], ItemAnterior] = field(default_factory=dict)
    metadados: dict[str, str] = field(default_factory=dict)


@dataclass
class Mudanca:
    situacao: str
    codigo: str
    produto: str
    variacao: str
    preco_antes: float | None = None
    preco_depois: float | None = None
    status_antes: str = ""
    status_depois: str = ""
    observacao: str = ""

    @property
    def delta(self) -> float | None:
        if self.preco_antes is None or self.preco_depois is None:
            return None
        return self.preco_depois - self.preco_antes

    @property
    def delta_pct(self) -> float | None:
        if not self.preco_antes or self.preco_depois is None:
            return None
        return (self.preco_depois / self.preco_antes - 1) * 100


@dataclass
class Comparacao:
    anterior: TabelaAnterior
    mudancas: list[Mudanca] = field(default_factory=list)
    referencia_pct: float | None = None
    origem_referencia: str = ""      # "declarado nas condições" | "mediana observada" | ""
    avisos: list[str] = field(default_factory=list)

    def contagem(self) -> dict[str, int]:
        c: dict[str, int] = defaultdict(int)
        for m in self.mudancas:
            c[m.situacao] += 1
        return dict(c)

    def resumo(self) -> str:
        c = self.contagem()
        partes = [f"{c[s]} {s}" for s in (NOVO, REMOVIDO, PRECO, STATUS, RENOMEADO) if c.get(s)]
        if self.referencia_pct is not None:
            partes.append(f"reajuste de referência {self.referencia_pct:+.1f}% "
                          f"({self.origem_referencia})")
        return "; ".join(partes) or "nenhuma mudança"


# ---------------------------------------------------------------- leitura da planilha anterior
def _coluna(ws, nomes: list[str]) -> tuple[dict[str, int], int]:
    """Mapeia nome do cabeçalho -> índice da coluna (1-based).

    O cabeçalho pode estar na linha 1 (planilhas antigas) ou depois da marca
    institucional (linha 6 no layout Novo Ambiente).
    """
    for idx, row in enumerate(ws.iter_rows(min_row=1, max_row=12), 1):
        cabecalho = {}
        for i, cell in enumerate(row, 1):
            if cell.value:
                cabecalho[str(cell.value).strip()] = i
        if all(n in cabecalho for n in nomes):
            return cabecalho, idx
    raise ValueError(f"aba '{ws.title}' sem as colunas {nomes}")


def ler_planilha(caminho: str) -> TabelaAnterior:
    """Lê uma planilha gerada por este programa e devolve os itens indexados por chave."""
    if not Path(caminho).exists():
        raise FileNotFoundError(f"tabela anterior não encontrada: {caminho}")
    wb = load_workbook(caminho, data_only=True, read_only=True)
    try:
        return _ler(wb, caminho)
    finally:
        wb.close()   # em read_only o arquivo fica aberto; no Windows isso trava o arquivo


def _ler(wb, caminho: str) -> TabelaAnterior:
    nome_aba = ABA_PRECOS if ABA_PRECOS in wb.sheetnames else (
        ABA_PRECOS_LEGADO if ABA_PRECOS_LEGADO in wb.sheetnames else None)
    if nome_aba is None:
        raise ValueError(f"'{caminho}' não tem a aba '{ABA_PRECOS}' "
                         "(esperada uma planilha gerada por este programa)")

    ws = wb[nome_aba]
    cab, linha_cab = _coluna(ws, ["Código", "Produto", "Variação", "Preço (R$)"])
    tabela = TabelaAnterior(caminho=caminho)
    for linha in ws.iter_rows(min_row=linha_cab + 1):
        def v(nome: str):
            if nome not in cab:
                return None
            cell = linha[cab[nome] - 1]
            return cell.value if cell is not None else None

        codigo = str(v("Código") or "").strip()
        if not codigo:
            continue
        preco = v("Preço (R$)")
        status = str(v("Status") or "").strip()
        if not status:
            if preco == "sob consulta":
                status = "sob consulta"
            elif preco in ("—", "-", "indisponível", None) and not isinstance(preco, (int, float)):
                status = "indisponível" if preco in ("—", "-", "indisponível") else ""
            else:
                status = "ativo"
        item = ItemAnterior(
            codigo=codigo,
            produto=str(v("Produto") or "").strip(),
            variacao=str(v("Variação") or "").strip(),
            preco=float(preco) if isinstance(preco, (int, float)) else None,
            status=status,
            pagina=v("Página") if "Página" in cab else None,
        )
        tabela.itens[(item.codigo, item.variacao)] = item

    _ler_meta(wb, tabela)
    return tabela


def _ler_meta(wb, tabela: TabelaAnterior) -> None:
    folhas = []
    if ABA_RESUMO in wb.sheetnames:
        folhas.append(wb[ABA_RESUMO])
    if ABA_CONDICOES in wb.sheetnames:
        folhas.append(wb[ABA_CONDICOES])
    for ws in folhas:
        for linha in ws.iter_rows(min_row=1, max_col=3):
            rotulos = [str(c.value or "").strip() for c in linha]
            valores = [c.value for c in linha]
            for i, rotulo in enumerate(rotulos):
                valor = valores[i + 1] if i + 1 < len(valores) else None
                if rotulo == "Tabela nº" and valor is not None:
                    tabela.metadados["tabela_numero"] = str(valor).strip()
                elif rotulo == "Fornecedor" and valor is not None:
                    tabela.metadados["fornecedor"] = str(valor).strip()


# ---------------------------------------------------------------- reajuste de referência
def _reajuste_declarado(condicoes: list[dict]) -> float | None:
    for c in condicoes:
        if c.get("tipo") == "reajuste" and c.get("percentual") is not None:
            return float(c["percentual"])
    return None


def _referencia(mudancas: list[Mudanca], condicoes: list[dict]) -> tuple[float | None, str]:
    declarado = _reajuste_declarado(condicoes)
    if declarado is not None:
        return declarado, "declarado nas condições"
    variacoes = [m.delta_pct for m in mudancas if m.situacao == PRECO and m.delta_pct is not None]
    if len(variacoes) >= 5:
        return statistics.median(variacoes), "mediana observada"
    return None, ""


# ---------------------------------------------------------------- comparação
def comparar(linhas: list[Linha], anterior: TabelaAnterior,
             condicoes: list[dict] | None = None,
             metadados: dict | None = None) -> Comparacao:
    """Compara a extração atual com a tabela anterior e anota as exceções nas linhas."""
    comp = Comparacao(anterior=anterior)
    atuais = {(l.codigo, l.variacao): l for l in linhas}
    por_chave_atual = atuais

    _conferir_numeracao(comp, anterior, metadados or {})

    for chave, l in por_chave_atual.items():
        antes = anterior.itens.get(chave)
        if antes is None:
            comp.mudancas.append(Mudanca(NOVO, l.codigo, l.produto, l.variacao,
                                         preco_depois=l.preco, status_depois=l.status))
            continue
        if antes.status != l.status:
            comp.mudancas.append(Mudanca(STATUS, l.codigo, l.produto, l.variacao,
                                         preco_antes=antes.preco, preco_depois=l.preco,
                                         status_antes=antes.status, status_depois=l.status))
        elif antes.preco is not None and l.preco is not None and abs(antes.preco - l.preco) >= 0.01:
            comp.mudancas.append(Mudanca(PRECO, l.codigo, l.produto, l.variacao,
                                         preco_antes=antes.preco, preco_depois=l.preco,
                                         status_antes=antes.status, status_depois=l.status))
        else:
            comp.mudancas.append(Mudanca(IGUAL, l.codigo, l.produto, l.variacao,
                                         preco_antes=antes.preco, preco_depois=l.preco,
                                         status_antes=antes.status, status_depois=l.status))

    for chave, antes in anterior.itens.items():
        if chave not in por_chave_atual:
            comp.mudancas.append(Mudanca(REMOVIDO, antes.codigo, antes.produto, antes.variacao,
                                         preco_antes=antes.preco, status_antes=antes.status))

    _marcar_renomeadas(comp)
    comp.referencia_pct, comp.origem_referencia = _referencia(comp.mudancas, condicoes or [])
    _alertar(comp, por_chave_atual)
    comp.mudancas.sort(key=lambda m: (_ordem(m), m.codigo, m.variacao))
    return comp


_ORDEM = {REMOVIDO: 0, NOVO: 1, RENOMEADO: 2, STATUS: 3, PRECO: 4, IGUAL: 5}


def _ordem(m: Mudanca) -> int:
    return _ORDEM.get(m.situacao, 9)


def _conferir_numeracao(comp: Comparacao, anterior: TabelaAnterior, metadados: dict) -> None:
    """A tabela nova diz qual substitui; se não bate com a anterior, a comparação pode ser a errada."""
    substitui = str(metadados.get("substitui") or "").strip()
    numero_anterior = anterior.metadados.get("tabela_numero", "").strip()
    if substitui and numero_anterior and substitui != numero_anterior:
        comp.avisos.append(
            f"A tabela nova declara que substitui a nº {substitui}, mas a planilha anterior "
            f"é da tabela nº {numero_anterior}. Confirmar se é a comparação certa.")


def _marcar_renomeadas(comp: Comparacao) -> None:
    """Um 'removido' e um 'novo' do mesmo código com o mesmo preço: provável troca de rótulo."""
    por_codigo: dict[str, dict[str, list[Mudanca]]] = defaultdict(lambda: {NOVO: [], REMOVIDO: []})
    for m in comp.mudancas:
        if m.situacao in (NOVO, REMOVIDO):
            por_codigo[m.codigo][m.situacao].append(m)

    for codigo, grupos in por_codigo.items():
        for saiu in list(grupos[REMOVIDO]):
            par = next((n for n in grupos[NOVO]
                        if n.situacao == NOVO and saiu.preco_antes is not None
                        and n.preco_depois is not None
                        and abs(n.preco_depois - saiu.preco_antes) < 0.01), None)
            if par is None:
                continue
            par.situacao = RENOMEADO
            par.preco_antes = saiu.preco_antes
            par.status_antes = saiu.status_antes
            par.observacao = _juntar(par.observacao,
                                     f"Mesmo preço da variação '{saiu.variacao}', que sumiu "
                                     f"da tabela. Provável troca de rótulo, não item novo.")
            comp.mudancas.remove(saiu)
            grupos[NOVO].remove(par)


def _alertar(comp: Comparacao, atuais: dict[tuple[str, str], Linha]) -> None:
    """Anota nas linhas as mudanças que uma pessoa precisa olhar."""
    ref = comp.referencia_pct
    for m in comp.mudancas:
        l = atuais.get((m.codigo, m.variacao))
        if m.situacao == REMOVIDO:
            continue  # não existe linha atual para anotar; aparece só na aba Mudanças
        if l is None:
            continue

        if m.situacao == NOVO:
            l.alertar(INFO, "Item novo: não estava na tabela anterior",
                      f"Cadastrar {m.codigo} · {m.variacao}")
        elif m.situacao == RENOMEADO:
            l.alertar(CONFERIR, "Variação possivelmente renomeada (mesmo preço de uma que sumiu)",
                      m.observacao)
        elif m.situacao == STATUS:
            l.alertar(CONFERIR, f"Status mudou: '{m.status_antes}' → '{m.status_depois}'",
                      "Confirmar com o fornecedor antes de alterar o cadastro")
        elif m.situacao == PRECO and m.delta_pct is not None:
            _alertar_preco(l, m, ref, comp.origem_referencia)


def _alertar_preco(l: Linha, m: Mudanca, ref: float | None, origem: str) -> None:
    pct = m.delta_pct
    assert pct is not None
    detalhe = f"{_br(m.preco_antes)} → {_br(m.preco_depois)} ({pct:+.1f}%)"

    if ref is None:
        nivel = REVISAR if abs(pct) > DESVIO_REVISAR else INFO
        l.alertar(nivel, f"Preço mudou desde a tabela anterior: {detalhe}",
                  "Sem reajuste de referência para comparar" if nivel == REVISAR else "")
        return

    desvio = pct - ref
    base = f"reajuste de referência {ref:+.1f}% ({origem})"
    if abs(desvio) > DESVIO_REVISAR or (ref > 0 and pct < 0):
        l.alertar(REVISAR, f"Preço mudou fora do reajuste: {detalhe}; {base}",
                  f"Desvio de {desvio:+.1f} pontos percentuais. Confirmar com o fornecedor.")
    elif abs(desvio) > DESVIO_CONFERIR:
        l.alertar(CONFERIR, f"Preço mudou acima/abaixo do reajuste: {detalhe}; {base}",
                  f"Desvio de {desvio:+.1f} pontos percentuais.")
    else:
        l.alertar(INFO, f"Preço reajustado dentro do esperado: {detalhe}; {base}")


def _br(v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _juntar(a: str, b: str) -> str:
    return f"{a}; {b}" if a else b
