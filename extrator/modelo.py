"""Modelo de dados comum a todas as fontes (texto nativo e visão)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Níveis de revisão
REVISAR = "REVISAR"    # provável erro: bloqueia até uma pessoa decidir
CONFERIR = "CONFERIR"  # sem segundo canal de checagem, ou mudança automática
INFO = "INFO"          # registrado, não exige ação

CODIGO_RE = re.compile(r"^[A-Z]{2,5}-\d{1,4}[A-Z]?$")
_PRECO_CENTAVOS = re.compile(r"^\d{1,3}(?:\.\d{3})*,\d{2}$|^\d+,\d{2}$")
_PRECO_SEM_CENTAVOS = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
TRACOS = {"—", "–", "-"}


@dataclass
class Alerta:
    nivel: str
    motivo: str
    sugestao: str = ""


@dataclass
class Linha:
    pagina: int
    secao: str
    codigo: str
    produto: str
    descricao: str = ""
    modelo: str = ""          # configuração / tamanho (ex.: "2 lugares", "Assento a 65 cm")
    medidas: str = ""
    rotulo: str = ""          # rótulo bruto da variação, antes de classificar
    acabamento: str = ""      # madeira, pedra, pintura
    revestimento: str = ""    # grade de tecido / couro
    preco_texto: str = ""     # exatamente como impresso
    preco: float | None = None
    status: str = "ativo"     # ativo | sob consulta | indisponível
    preco_impresso: float | None = None   # quando a errata corrige o valor
    preco_promo: float | None = None
    promo_ate: str = ""
    observacao: str = ""
    origem: str = ""          # "texto nativo" | "visão (IA)"
    alertas: list[Alerta] = field(default_factory=list)

    @property
    def variacao(self) -> str:
        return " · ".join(p for p in (self.modelo, self.acabamento, self.revestimento) if p)

    @property
    def nivel(self) -> str:
        niveis = {a.nivel for a in self.alertas}
        for n in (REVISAR, CONFERIR, INFO):
            if n in niveis:
                return n
        return "OK"

    def alertar(self, nivel: str, motivo: str, sugestao: str = "") -> None:
        self.alertas.append(Alerta(nivel, motivo, sugestao))


def eh_preco(texto: str) -> bool:
    t = texto.replace("R$", "").strip()
    return bool(_PRECO_CENTAVOS.match(t) or _PRECO_SEM_CENTAVOS.match(t)
                or t in TRACOS or t.lower() == "sob consulta")


def interpretar_preco(texto: str) -> tuple[float | None, str, str | None]:
    """Converte o texto impresso em (valor, status, aviso_de_formato)."""
    t = texto.replace("R$", "").strip().rstrip(".")
    if t in TRACOS:
        return None, "indisponível", None
    if t.lower() == "sob consulta":
        return None, "sob consulta", None
    if _PRECO_CENTAVOS.match(t):
        return float(t.replace(".", "").replace(",", ".")), "ativo", None
    if _PRECO_SEM_CENTAVOS.match(t):
        return float(t.replace(".", "")), "ativo", "Preço impresso sem centavos (formato fora do padrão)"
    return None, "ilegível", f"Texto de preço não reconhecido: '{texto}'"


def classificar_rotulo(rotulo: str, grades: set[str]) -> tuple[str, str]:
    """Separa o rótulo de uma variação em (acabamento, revestimento)."""
    r = rotulo.strip()
    if r.lower() in grades:
        return "", r
    if "," in r:
        a, b = r.split(",", 1)
        return a.strip(), b.strip()
    return r, ""
