# Tabela de preços em PDF → planilha (case Novo Ambiente)

Protótipo que lê a tabela de preços de um fornecedor em PDF e gera uma planilha com
**produto, variação e preço**, além de uma **fila de revisão humana** só com as exceções.

## As três entregas do case

| | Entrega | Onde |
|---|---|---|
| 1 | Discovery: quem entrevistar e o que medir | [`docs/01-discovery.md`](docs/01-discovery.md) · fonte em [`docs/discovery-novo-ambiente.pdf`](docs/discovery-novo-ambiente.pdf) |
| 2 | Desenho da solução: onde entra a IA e onde entra a pessoa | [`docs/02-desenho-da-solucao.md`](docs/02-desenho-da-solucao.md) |
| 3 | Protótipo que lê o PDF e gera a planilha | este repositório · planilha em [`saida/precos_extraidos.xlsx`](saida/precos_extraidos.xlsx) |
| + | Resumo das ferramentas usadas | [`docs/03-ferramentas.md`](docs/03-ferramentas.md) |

```bash
pip install -r requirements.txt
python extrair.py input/tabela.pdf -o saida/precos_extraidos.xlsx

# diff contra a tabela do mês passado (gera a aba Mudanças)
python extrair.py input/tabela.pdf -o saida/precos_tabela27.xlsx \
       --anterior saida/precos_tabela26.xlsx

pytest tests/                          # 19 testes
python tests/test_extracao.py          # 104/104 preços contra gabarito digitado à mão
```

Ou pela interface, que é como se mostra para quem não usa terminal:

```bash
python -m app.servidor                 # abre em http://127.0.0.1:8000
```

## Princípio

**Código onde dá, IA onde precisa, pessoa onde importa.**

| Etapa | Quem faz | Por quê |
|---|---|---|
| Triagem por página | Código | Página tem texto nativo? Vai para o código. É imagem? Vai para a visão. |
| Páginas 1 a 4 (texto nativo) | Código (pdfplumber + coordenadas) | Número exato, custo zero, sem OCR e sem risco de alucinação |
| Preço riscado | Código (geometria) | O risco é uma linha vetorial desenhada sobre o número |
| Página 5 (escaneada) | IA com visão | Não tem texto. A IA devolve JSON no formato fixo, não "texto solto" como o Tesseract |
| Errata, condições, rodapés | IA (texto) | Linguagem natural ("volta a valer R$ 1.650 depois de 31/01") |
| Normalização, errata, validação | Código | Regras auditáveis e repetíveis |
| Exceções | Pessoa | Aba **Revisão**: 9 de 104 linhas |

## Armadilhas do PDF e como foram tratadas

| Armadilha | Tratamento |
|---|---|
| Nome do produto só na 1ª linha (célula mesclada), inclusive entre páginas (IPE-03) | Contexto herdado entre linhas e páginas |
| JAT-02 Grade 2 = 1.389,00 | **REVISAR**: 9% da mediana; sugere 13.890,00 (falta um dígito). Não corrige sozinho |
| CAM-01 couro 7.490 → errata 7.940 | Aplicada; guarda o impresso; **CONFERIR** |
| ALE-65 riscado 1.650 + promo 1.390 | Preço-base 1.650, promo 1.390 até 31/01/2027. **Confirmado por dois canais** (risco no PDF = texto da nota) |
| "—" e "sob consulta" | Status `indisponível` / `sob consulta`, nunca preço zero |
| "R$ 2.350" sem centavos | Normalizado + INFO |
| Travertino sai de linha em 31/03 | Observação + INFO |
| Página 5 escaneada | Visão por IA + **CONFERIR** (único canal) |
| Condições (IPI 5%, COM +8%, 3% à vista) | Aba **Condições**, estruturada |

## Interface local

`python -m app.servidor` sobe uma página onde se arrasta o PDF e se acompanha a extração
passo a passo, até baixar a planilha. Serve para demonstrar o processo a quem decide, não
só para rodar.

Não há um segundo pipeline por trás dela: o servidor chama o **mesmo `processar()`** da
linha de comando e repassa os eventos que ele já emitia para a aba Log. Cada linha na tela
mostra o método real (código ou IA) e o tempo real daquela etapa.

O que a tela deixa evidente, e que uma planilha sozinha não conta:

- **a triagem** — 4 páginas lidas por código, 1 por visão de IA, com a marca em cada linha;
- **o custo** — 2 chamadas de IA, 0 pagas (vieram do cache);
- **a proporção que importa** — 95 linhas passam por código e regras, **9 sobem para uma
  pessoa**, numa barra em vez de um número solto.

Duas honestidades embutidas na interface:

- A **exibição** de cada passo é espaçada em 340 ms para dar tempo de ler; o tempo impresso
  em cada linha é o que a etapa levou de verdade. Com `prefers-reduced-motion`, não há pausa.
- Se o PDF tiver página escaneada fora do cache e não houver `ANTHROPIC_API_KEY`, a tela diz
  exatamente isso, em vez de falhar em silêncio. E avisa que um PDF de outro fornecedor
  provavelmente tem layout diferente do que este protótipo foi calibrado para ler.

O PDF enviado vai para uma pasta temporária e não sai da máquina — exceto a página
escaneada, quando precisa ir à API.

## Diff contra a tabela anterior

`--anterior <planilha>` compara a extração nova com a planilha gerada no mês passado e
acrescenta a aba **Mudanças**. A pergunta deixa de ser "qual o preço?" e passa a ser
"o que mudou desde a última tabela?", que é o que um reajuste de fornecedor obriga a conferir.

A chave é **código + variação**, lida da aba Preços pelo nome das colunas (não pela posição).

| Situação | O que é | Vai para a fila? |
|---|---|---|
| `removido` | Existia na tabela anterior e sumiu | Só na aba Mudanças (não há linha nova para anotar) |
| `novo` | Não estava na anterior | INFO |
| `variação renomeada` | Um `removido` e um `novo` do mesmo código com o **mesmo preço** | CONFERIR — provável troca de rótulo, não item novo |
| `status alterado` | `sob consulta` → `ativo`, `ativo` → `indisponível`… | CONFERIR |
| `preço alterado` | Preço diferente | Depende do desvio (abaixo) |

### Reajuste de referência

Reajuste de fornecedor costuma ser quase uniforme; o que interessa é **quem fugiu dele**.

1. Se as Condições declaram um percentual de reajuste, ele é a referência.
2. Se não declaram — é o caso desta tabela, que diz "preços sujeitos a alteração sem aviso" —
   usa-se a **mediana** das variações observadas (a partir de 5 itens alterados).

| Desvio em relação à referência | Nível |
|---|---|
| até 5 pontos percentuais | INFO (reajustado dentro do esperado) |
| mais de 5 pp | CONFERIR |
| mais de 20 pp, ou queda quando a referência é de alta | REVISAR |

No exemplo (tabela 26 → 27, reajuste de 8%): 98 preços alterados, e a fila recebe só os
4 casos que fogem — +60%, +15%, a mudança de status e a variação renomeada. Mesmo espírito
da regra "preço fora da curva" de `regras.py`: o volume vai para a planilha, a exceção vai
para a pessoa.

A tabela nova declara qual substitui (`tabela 27 substitui a 26`). Se isso não bate com o
número da planilha anterior, a aba Mudanças abre com um aviso: pode ser a comparação errada.

## Custo

- IA usada em **2 de 6 etapas** (1 página escaneada + 1 chamada de notas).
- **Haiku primeiro**: se a validação reprova a saída, escala para o **Sonnet** (testado com API simulada).
- **Cache por hash do conteúdo**: a mesma página nunca é paga duas vezes.
- Diff contra a tabela anterior: feito (`--anterior`), e sem IA nenhuma.
- Roadmap: "receita" de layout por fornecedor — a IA descreve o layout uma vez, o código roda todo mês.

## Sobre o cache incluído

O desenvolvimento foi feito num ambiente sem acesso à internet. As duas respostas de IA em `cache/`
seguem exatamente o esquema JSON que a API devolve, mas foram produzidas durante o desenvolvimento,
não por chamada de API (o campo `origem` diz isso). Para gerar pela API:

```bash
export ANTHROPIC_API_KEY=...
python extrair.py input/tabela.pdf --sem-cache
```

A chave do cache é o hash dos bytes do stream da imagem **como estão gravados no arquivo**,
sem aplicar os filtros `/DCTDecode` e `/ASCII85Decode`. A primeira versão hasheava os bytes
decodificados (`page.images[i].data`), que mudam conforme a versão do pypdf: com o pypdf 7.x
o cache entregue junto com o projeto deixava de ser encontrado e o programa pedia uma chave
de API para refazer um trabalho já pago. `tests/test_cache.py` cobre isso.

## Estrutura

```
extrair.py              orquestrador (CLI)
extrator/pdf_nativo.py  grade, cards, preço riscado, notas livres (sem IA)
extrator/ia.py          visão + notas, saída estruturada, escalonamento, cache (HTTP puro, sem SDK)
extrator/regras.py      normalização, errata/promoções, validação
extrator/comparacao.py  diff contra a tabela anterior (sem IA)
extrator/planilha.py    abas Preços, Revisão, Mudanças, Condições, Log
app/servidor.py         interface local (FastAPI): upload, progresso por SSE, download
app/web/                a página (HTML, CSS e JS sem framework nem build)
tests/test_extracao.py  gabarito independente (104 preços)
tests/test_comparacao.py diff, com a tabela anterior fabricada a partir da extração real
tests/test_cache.py     regressão da chave de cache
tests/test_servidor.py  interface: upload, eventos e download
```
