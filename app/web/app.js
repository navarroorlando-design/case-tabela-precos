"use strict";

/* Interface da extração.
 *
 * Os eventos vêm do pipeline real por SSE. A tela só pausa a *exibição* de cada passo
 * (RITMO ms) para dar tempo de ler — o tempo mostrado em cada linha é o que a etapa
 * levou de verdade, não o da animação. Com prefers-reduced-motion, não há pausa. */

const RITMO = 340;

const $ = (id) => document.getElementById(id);

const areas = {
  solta: $("area-solta"),
  processo: $("area-processo"),
  fim: $("area-fim"),
  erro: $("area-erro"),
};

const semMovimento = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let trabalhoAtual = null;

function mostrar(nome) {
  for (const [chave, secao] of Object.entries(areas)) secao.hidden = chave !== nome;
}

/* No fim, o resultado sobe para o topo: o número que importa fica acima da dobra.
   A lista de passos continua abaixo, porque a triagem explica o número. */
function revelar(nome) {
  areas.solta.hidden = true;
  areas.processo.hidden = false;
  areas.fim.hidden = nome !== "fim";
  areas.erro.hidden = nome !== "erro";
}

/* ---------------------------------------------------------------- envio */
const entrada = $("arquivo");
const solta = $("solta");

solta.addEventListener("dragover", (e) => {
  e.preventDefault();
  solta.classList.add("sobre");
});

for (const evento of ["dragleave", "dragend"]) {
  solta.addEventListener(evento, () => solta.classList.remove("sobre"));
}

solta.addEventListener("drop", (e) => {
  e.preventDefault();
  solta.classList.remove("sobre");
  const arquivo = e.dataTransfer?.files?.[0];
  if (arquivo) enviar(arquivo);
});

entrada.addEventListener("change", () => {
  if (entrada.files[0]) enviar(entrada.files[0]);
});

$("outra").addEventListener("click", reiniciar);
$("outra-erro").addEventListener("click", reiniciar);

function reiniciar() {
  entrada.value = "";
  $("passos").replaceChildren();
  $("nota-arquivo").textContent = "";
  mostrar("solta");
  entrada.focus();   // o input está visualmente oculto, mas é ele que recebe foco
}

async function enviar(arquivo) {
  if (!arquivo.name.toLowerCase().endsWith(".pdf")) {
    $("nota-arquivo").textContent = "Só PDF, por enquanto.";
    return;
  }

  $("nome-arquivo").textContent = arquivo.name;
  $("passos").replaceChildren();
  aguardando("Lendo o documento…");
  mostrar("processo");

  const corpo = new FormData();
  corpo.append("arquivo", arquivo);

  let resposta;
  try {
    resposta = await fetch("/api/extrair", { method: "POST", body: corpo });
  } catch {
    return falhar("Não consegui falar com o servidor local. Ele ainda está rodando?");
  }

  if (!resposta.ok) {
    const dados = await resposta.json().catch(() => ({}));
    return falhar(dados.detail || `O servidor recusou o arquivo (${resposta.status}).`);
  }

  const { trabalho } = await resposta.json();
  trabalhoAtual = trabalho;
  acompanhar(trabalho);
}

/* ---------------------------------------------------------------- progresso */
function acompanhar(trabalho) {
  const fonte = new EventSource(`/api/eventos/${trabalho}`);
  const fila = [];
  let drenando = false;
  let encerrado = false;

  fonte.onmessage = (e) => {
    fila.push(JSON.parse(e.data));
    if (!drenando) drenar();
  };

  /* O EventSource dispara error quando o servidor fecha o fluxo. Com a pausa
     de leitura, isso pode acontecer antes de a fila mostrar o evento de fim. */
  fonte.onerror = () => {
    fonte.close();
    if (encerrado || !areas.fim.hidden || !areas.erro.hidden) return;
    const aindaMostrando = () => {
      if (encerrado || !areas.fim.hidden || !areas.erro.hidden) return;
      if (fila.length || drenando) {
        setTimeout(aindaMostrando, 50);
        return;
      }
      falhar("A conexão com o servidor caiu no meio da extração.");
    };
    aindaMostrando();
  };

  async function drenar() {
    drenando = true;
    while (fila.length) {
      const evento = fila.shift();
      aplicar(evento);
      if (evento.tipo === "encerrado") {
        encerrado = true;
        fonte.close();
        drenando = false;
        return;
      }
      if (!semMovimento && evento.tipo === "etapa") {
        await new Promise((r) => setTimeout(r, RITMO));
      }
    }
    drenando = false;
  }
}

function aplicar(evento) {
  switch (evento.tipo) {
    case "documento":
      aguardando(evento.paginas === 1
        ? "1 página. Verificando se tem camada de texto…"
        : `${evento.paginas} páginas. Verificando quais têm camada de texto…`);
      break;
    case "etapa":
      $("passos").append(montarPasso(evento));
      aguardando("Processando…");
      break;
    case "fim":
      concluir(evento);
      break;
    case "erro":
      falhar(evento.mensagem, evento.classe);
      break;
  }
}

function montarPasso(e) {
  const li = document.createElement("li");
  li.className = "passo";
  if (e.ia === "sim") li.classList.add("com-ia");
  if (e.etapa === "Ajuste sem item" || e.metodo === "Atenção") li.classList.add("alerta");

  const etapa = document.createElement("span");
  etapa.className = "etapa";
  etapa.textContent = e.etapa;

  const metodo = document.createElement("span");
  metodo.className = "metodo";
  metodo.append(document.createTextNode(e.metodo || ""));
  if (e.detalhe) {
    const detalhe = document.createElement("span");
    detalhe.className = "detalhe";
    detalhe.textContent = ` — ${e.detalhe}`;
    metodo.append(detalhe);
  }

  const tempo = document.createElement("span");
  tempo.className = "tempo";
  tempo.textContent = formatarTempo(e.segundos);

  li.append(etapa);
  if (e.ia === "sim" || e.ia === "não") {
    const marca = document.createElement("span");
    marca.className = e.ia === "sim" ? "marca ia" : "marca codigo";
    marca.textContent = e.ia === "sim" ? "IA" : "código";
    li.append(marca);
  }
  li.append(metodo, tempo);
  return li;
}

function formatarTempo(segundos) {
  if (typeof segundos !== "number") return "";
  if (segundos < 0.01) return "< 0,01 s";
  return `${segundos.toFixed(2).replace(".", ",")} s`;
}

function aguardando(texto) {
  $("pensando-texto").textContent = texto;
  $("pensando").hidden = false;
}

/* ---------------------------------------------------------------- fim */
function concluir(e) {
  $("pensando").hidden = true;

  const direto = (e.niveis.OK || 0) + (e.niveis.INFO || 0);
  const revisao = e.revisao || 0;

  $("n-linhas").textContent = e.linhas;
  $("n-direto").textContent = direto;
  $("n-revisao").textContent = revisao;
  $("n-ia").textContent = e.chamadas_pagas;

  const total = Math.max(direto + revisao, 1);
  $("fatia-direto").style.width = `${(direto / total) * 100}%`;
  $("fatia-revisao").style.width = `${(revisao / total) * 100}%`;

  const partes = [];
  if (e.fornecedor) partes.push(e.fornecedor);
  if (e.tabela) partes.push(`tabela nº ${e.tabela}`);
  partes.push(e.chamadas_pagas === 0
    ? `nenhuma chamada paga de IA (${e.chamadas_cache} do cache)`
    : `${e.chamadas_pagas} chamada(s) paga(s) de IA`);
  $("fornecedor").textContent = partes.join(" · ");

  $("baixar").href = `/api/planilha/${trabalhoAtual}`;

  revelar("fim");
  areas.fim.scrollIntoView({ behavior: semMovimento ? "auto" : "smooth", block: "nearest" });
}

/* ---------------------------------------------------------------- erro */
function falhar(mensagem, classe) {
  $("pensando").hidden = true;
  $("baixar").removeAttribute("href");
  $("mensagem-erro").textContent = mensagem;
  $("dica-erro").textContent = classe === "sem_chave"
    ? "Este PDF tem uma página escaneada que ainda não está no cache. "
      + "Defina ANTHROPIC_API_KEY no ambiente e reinicie o servidor para que a IA possa lê-la."
    : "Se for um PDF de outro fornecedor, o layout provavelmente é diferente do que este "
      + "protótipo foi calibrado para ler.";
  revelar("erro");
}
