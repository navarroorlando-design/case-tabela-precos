# 2. Desenho da solução: onde entra a IA e onde entra a pessoa

> **Código onde dá, IA onde precisa, pessoa onde importa.**

A regra não é estética, é de custo e de risco. Ela se aplica assim:

| Camada | Quando usar | Por quê |
|---|---|---|
| **Código** | A resposta é exata e verificável: número impresso, geometria, cálculo, comparação | Custo zero, repetível, auditável e **não alucina** |
| **IA** | A entrada é linguagem ou imagem e não há regra estável: página escaneada, errata em português, layout novo | É a única coisa que lê o que não tem estrutura — mas sempre com **saída estruturada** e sempre **validada por código depois** |
| **Pessoa** | A decisão é de negócio, ou falta um segundo canal de confirmação | Preço fora da curva, mudança de status, SKU novo: errar aqui custa caro e a máquina não tem como saber sozinha |

O ponto que organiza tudo: **a IA nunca é a última palavra**. Tudo que ela devolve passa
por validação determinística antes de virar dado. Ela propõe; o código confere; a pessoa
decide o que sobrou.

---

## Fluxo ponta a ponta

O discovery parte a jornada em três momentos: receber o PDF, conferir, carregar no ERP.
O fluxo abaixo cobre os três. O protótipo fecha o primeiro e a fila do segundo; a carga
no ERP depende da resposta de TI.

```
  ┌─ 1. CHEGADA ──────────────────────────────────────────────┐
  │  e-mail / pasta monitorada                                │
  │  IA leve: é tabela de preços? de quem? qual vigência?     │
  │  Código: registra, arquiva, deduplica                     │
  └───────────────────────────────┬───────────────────────────┘
                                  ▼
  ┌─ 2. TRIAGEM POR PÁGINA ───────────────────────────────────┐
  │  Código: a página tem camada de texto?                    │
  └──────────────┬──────────────────────────┬─────────────────┘
          tem texto                    é imagem
                 ▼                          ▼
  ┌─ 3a. EXTRAÇÃO POR CÓDIGO ───┐  ┌─ 3b. EXTRAÇÃO POR IA ────┐
  │  coordenadas, colunas,      │  │  visão, saída em JSON    │
  │  cards, preço riscado       │  │  fixo, nada de texto     │
  │  custo zero, número exato   │  │  solto                   │
  └──────────────┬──────────────┘  └────────────┬─────────────┘
                 └────────────┬─────────────────┘
                              ▼
  ┌─ 4. TEXTO LIVRE → ESTRUTURA ──────────────────────────────┐
  │  IA: errata, condições comerciais, promoções, grades      │
  │  → JSON com esquema fixo                                  │
  └───────────────────────────────┬───────────────────────────┘
                                  ▼
  ┌─ 5. NORMALIZAÇÃO E VALIDAÇÃO ─────────────────────────────┐
  │  CÓDIGO. Tudo que a IA devolveu passa por aqui:           │
  │  formato de preço · errata aplicada · preço fora da curva │
  │  sequência de grades · duplicidade · campos obrigatórios  │
  └───────────────────────────────┬───────────────────────────┘
                                  ▼
  ┌─ 6. DIFF CONTRA O MÊS ANTERIOR ───────────────────────────┐
  │  Código: entrou, saiu, mudou de preço, mudou de status    │
  │  quem fugiu do reajuste de referência                     │
  └───────────────────────────────┬───────────────────────────┘
                                  ▼
  ┌─ 7. FILA DE EXCEÇÕES ─────────────────────────────────────┐
  │  PESSOA. Só o que o código não conseguiu confirmar.       │
  │  A decisão é registrada — e lembrada no mês seguinte.     │
  └───────────────────────────────┬───────────────────────────┘
                                  ▼
  ┌─ 8. ENTRADA NO SISTEMA ───────────────────────────────────┐
  │  Código: de-para código do fornecedor → SKU interno,      │
  │  arquivo de importação ou API, idempotente                │
  │  Pessoa: confirma SKU novo (nunca a IA)                   │
  └───────────────────────────────────────────────────────────┘
```

**IA em 2 das 6 etapas de processamento.** As outras quatro são código puro.

---

## O contrato com a pessoa: três níveis

A fila humana não é "confira tudo". É uma lista curta, classificada, com motivo e sugestão.

| Nível | O que significa | Exemplo real do PDF do case |
|---|---|---|
| **REVISAR** | Provável erro. Bloqueia até alguém decidir. | `JAT-02 Grade 2 = 1.389,00` — 9% da mediana das outras variações. Sugere 13.890,00 (falta um dígito) e **não corrige sozinho**. |
| **CONFERIR** | Sem segundo canal de checagem, ou mudança automática aplicada | `CAM-01 couro`: errata mudou 7.490 → 7.940. Aplicado, mas guardando o valor impresso. |
| **INFO** | Registrado, não exige ação | `ALE-65`: promoção **confirmada por dois canais** — o preço riscado no PDF bate com o texto da nota. Deixa de exigir conferência. |

No PDF do case: **104 linhas, 9 sobem para uma pessoa.** As outras 95 passam por código e
regras. Esse número — não a acurácia — é o que mede a solução.

> A confirmação cruzada é o mecanismo mais importante do desenho: quando dois canais
> independentes (a geometria do risco no PDF e o texto da nota lido pela IA) dizem a mesma
> coisa, a linha **desce** de nível. Quando discordam, **sobe**. É assim que a fila fica
> curta sem ficar perigosa.

---

## Onde a IA explicitamente **não** entra

Tão importante quanto onde ela entra:

- **Não calcula preço.** Nenhuma aritmética passa por modelo.
- **Não corrige número.** Acha suspeito? Sinaliza para uma pessoa; não conserta.
- **Não decide SKU.** Errar o SKU é pior que errar o preço, porque ninguém percebe.
- **Não aprova.** Aprovação é ato humano, com nome e data.
- **Não lê página que tem texto nativo.** Seria pagar para errar mais.

---

## Controle de custo

| Mecanismo | Efeito |
|---|---|
| Triagem antes de chamar | 4 das 5 páginas do case nunca chegam à IA |
| **Modelo barato primeiro** | Haiku; sobe para Sonnet só se a validação reprovar a saída |
| **Saída estruturada** (tool use com JSON Schema) | Elimina remontar tabela com regex em cima de texto solto |
| **Cache por hash de conteúdo** | A mesma página nunca é paga duas vezes |
| **Receita de layout por fornecedor** | A IA descreve o layout **uma vez**; o código roda todo mês |

Resultado medido no PDF do case: **2 chamadas de IA, 0 pagas na segunda execução.**

---

## Como o desenho degrada

Um desenho só é sério se você souber o que acontece quando cada peça falha:

| Se falhar | O que acontece |
|---|---|
| A IA fica fora do ar | As páginas com texto nativo continuam saindo por código |
| O fornecedor muda o layout | A validação **acusa** em vez de passar preço errado adiante |
| A IA alucina um valor | A validação determinística barra: formato, curva, sequência de grades |
| O de-para de SKU falha | A linha fica na fila, não entra errada no ERP |
| Ninguém revisa a fila | Nada é publicado: `REVISAR` bloqueia |

O princípio: **falhar visível, nunca falhar silencioso.**

---

## Como medir que está funcionando

Ligado direto aos outcomes do discovery:

| Nível | Indicador | No PDF do case |
|---|---|---|
| Produto | % de linhas que passam sem pessoa | 95 de 104 |
| Produto | Tamanho da fila de exceções | 9 linhas, com motivo e sugestão |
| Produto | Custo de IA por tabela | 2 chamadas; 0 pagas na segunda execução |
| Produto | Erros que escapam por 100 linhas | Medido como no discovery: reprocessamento cego |
| Negócio | Lead time chegada → preço no sistema | Depende do ERP; a planilha sozinha não fecha esse número |

A fila deve encolher ao longo dos meses, conforme as decisões da pessoa viram memória.

---

## Roadmap, honesto sobre o que existe

| Fase | O que | Estado |
|---|---|---|
| **0** | Extração, validação, fila de exceções e diff mensal — um fornecedor | **Feito** (protótipo + interface) |
| **1** | Fechar o ciclo da revisão (a decisão volta e é lembrada) + entrada no sistema com de-para de SKU | A seguir — é o que termina o "digita" |
| **2** | Receita de layout por fornecedor → escala para os demais | É o que resolve "cada uma num formato" |
| **3** | Chegada automática, alerta de vigência, impacto a jusante (orçamentos e pedidos abertos afetados) | Onde o projeto deixa de ser esteira e vira controle |

### A pergunta aberta que muda a fase 1

**Qual sistema recebe os preços e ele aceita importação?** Se aceita, a fase 1 elimina a
digitação. Se não aceita, a entrega continua sendo planilha e o ganho é de conferência,
não de digitação — ainda vale, mas é outro número. É a primeira pergunta que eu faria.
