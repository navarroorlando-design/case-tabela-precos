# 1. Discovery: quem entrevistar e o que medir

> Fonte deste discovery: o plano metodológico em
> [`discovery-novo-ambiente.pdf`](discovery-novo-ambiente.pdf), alinhado ao
> *Continuous Discovery Habits* de Teresa Torres. O que segue é a versão operacional
> para o case: outcomes, quem ouvir, o que medir e quais premissas o protótipo já testa.

O problema não é “ler PDF”. É o ciclo mensal em que tabelas de fornecedores chegam em
formatos diferentes, alguém confere e digita, e o preço no sistema atrasa. Isso corrói
margem (venda com preço defasado), gasta hora qualificada em digitação e atrasa
lançamento e correção para vendas.

O discovery começa pelo **outcome**, não pela ferramenta.

---

## Outcomes

| Nível | O que medir | Papel |
|---|---|---|
| **Negócio** (tardio) | % de vendas com preço vigente; custo das horas de digitação; tempo até o lançamento chegar em vendas | Diz se o projeto valeu. Não serve para ajuste semanal. |
| **Produto** (avançado) | Tempo por tabela; taxa de divergência PDF × sistema; % de linhas sem intervenção humana | É o que o time consegue mover. No PDF do case, a linha de base do protótipo é **95 de 104 linhas sem pessoa**. |
| **Aprendizado** | Correções manuais por tabela; quantos layouts de fato distintos existem | Orienta as primeiras semanas, enquanto ainda não há histórico. |

Metas como “de 3 h para 15 min” ou “erro abaixo de 1%” só entram depois da linha de base.
Sem medir o processo atual, qualquer meta é chute.

A frase do enunciado tem dois verbos: alguém **confere** e **digita**. Digitar 104 linhas
acaba. Conferir é julgamento. O discovery precisa descobrir **qual dos dois custa mais**.

---

## Quem entrevistar

Os clientes deste produto são internos. Entrevista boa reconstrói a **última vez** que a
pessoa processou uma tabela, do e-mail até o preço liberado. Perguntar “que sistema você
gostaria” produz especulação.

> “Me conte em detalhes como foi a última vez que você recebeu uma tabela de preços em
> PDF de um fornecedor com catálogo complexo. Desde o momento em que o e-mail chegou até
> a liberação final: o que aconteceu primeiro? Qual foi o momento mais frustrante? Como
> você resolveu as ambiguidades de material?”

### 1. Quem opera — precificação, cadastro, compras

É quem vive o PDF, a matriz de acabamentos e a digitação. **Antes da entrevista, observar.**
Pedir para a pessoa processar uma tabela real, cronometrar, sem ajudar.

- Quanto tempo leva, separado em baixar / conferir / digitar?
- Em que ponto ela para e abre o WhatsApp do representante?
- O que ela confere, e contra o quê: tabela antiga, pedido, sistema?
- Um erro que pegou. Um que passou.
- O que faz com errata, promoção, “sob consulta” e item fora de linha?

### 2. Quem fala com o fornecedor — comprador, relacionamento

Frequência de envio, motivo da troca de tabela, e a pergunta mais barata do discovery:

> **“Vocês conseguem mandar essa tabela em Excel ou CSV?”**

Fornecedor que manda planilha sai do problema. Às vezes o melhor pipeline é um telefonema.

### 3. Quem usa o preço depois — vendas, orçamento, loja

É aqui que aparece o valor. Orçamento com preço velho, espera por item ainda não
cadastrado, pedido aberto quando a tabela muda. No PDF do case, a produção é de
**45 dias úteis**: preço atrasado em janeiro vira margem em março.

### 4. Quem aprova e quem sente a margem — gerência comercial, controladoria

- O que faz rejeitar um cadastro que chegou pronto?
- Até que diferença a operação resolve sozinha?
- Erro de preço de compra aparece onde: fechamento, margem, nunca?

### 5. Quem cuida do sistema — TI ou ERP

Uma resposta muda o desenho:

- Qual sistema recebe o preço? Aceita **importação**? Em que formato?
- Tem API? Existe histórico, ou o preço novo sobrescreve o antigo?
- A chave é código do fornecedor, SKU interno, ou os dois?

Se o ERP não importa, a planilha troca “digitar olhando o PDF” por “digitar olhando o
Excel”. O ganho cai. Esta pergunta vem cedo.

---

## O que medir na linha de base

Tudo abaixo é medido **antes**. Os mesmos números viram o ROI depois.

| Frente | Medidas |
|---|---|
| Volume e forma | Fornecedores e periodicidade; linhas (SKU × variação) por mês; PDF texto nativo vs escaneado; quantos layouts distintos cobrem 80% do volume |
| Tempo | Minutos por tabela, separados em conferir e digitar; lead time e-mail → preço no sistema; retrabalho na mesma tabela |
| Qualidade | Erros por 100 linhas; como o erro é descoberto; tempo até achar; custo do erro |
| Exceção | % de linhas que pedem julgamento; dúvidas que viram contato com o fornecedor |

Duas técnicas dão número sem projeto de TI:

**Planilha de bordo.** Quem opera anota, por tabela: início, fim, dúvidas, vezes que
falou com o fornecedor. Duas semanas bastam.

**Reprocessamento cego.** Pegar 10 tabelas já processadas e comparar o sistema com o PDF,
linha a linha. Isso dá a taxa de erro real agora e vira o conjunto de teste da automação.

---

## Árvore de oportunidades

A jornada do analista tem três momentos. A solução só entra depois da dor.

| Momento | Oportunidade | Soluções a comparar |
|---|---|---|
| **1. Triagem e recebimento** | Fornecedor muda tabela sem aviso; cada PDF vem diferente; item descontinuado some no meio do arquivo | Portal do fornecedor; leitura automática do PDF; RPA por fornecedor |
| **2. Conferência** | Matriz de tecido, madeira e medida é difícil de validar; medo de aprovar carga sem olhar tudo | Painel por exceção: a pessoa vê só o que o código não confirmou |
| **3. Carga no ERP** | Remontar CSV/Excel no formato rígido do sistema | Importação ou API, com validação de esquema antes de gravar |

Comparar as três soluções do momento 1 evita decidir no escuro. Portal exige adesão do
fornecedor. RPA quebra quando o layout muda. Leitura do PDF funciona com o arquivo que
já chega hoje — e é o recorte do protótipo.

---

## Premissas a testar antes de construir o resto

| Premissa | Teste | O que o case já mostrou |
|---|---|---|
| **Exequibilidade** | Extrair tabelas históricas e medir acerto, sem interface | No PDF de exemplo: **104/104** preços, com código nas páginas com texto e IA só na página escaneada e nas notas |
| **Usabilidade** | Analista fecha a fila de exceções em poucos minutos | A fila do case tem **9 linhas**, com motivo e sugestão. Falta o teste com quem opera. |
| **Viabilidade** | Custo de IA por tabela contra hora economizada | No case: 2 chamadas, 0 pagas na segunda execução por causa do cache. Falta o custo-hora real da operação. |

A premissa de extração **não** é “OCR/LLM no PDF inteiro com 90%”. Página com texto nativo
sai por código, com o número impresso. IA entra onde não há texto ou onde a regra está
escrita em português livre.

---

## Hipóteses

Declaradas como hipóteses, para o discovery derrubar:

1. O gargalo não é digitar: é conferir e esperar o preço entrar no sistema.
2. Poucos fornecedores concentram o volume. Automatizar os maiores resolve a maior parte.
3. Parte dos erros nunca é descoberta, porque ninguém compara com a tabela anterior.
4. Algum fornecedor já consegue mandar Excel e ninguém pediu.
5. O trabalho acaba quando o preço está no ERP, não quando a planilha fica pronta.

---

## O que sai do discovery

- Linha de base de tempo, erro e lead time, por fornecedor.
- Ranking volume × dificuldade, que define a ordem de construção.
- A resposta do ERP: a entrega é planilha ou importação.
- O conjunto de teste com tabelas antigas.
- A lista de exceções reais, que vira a regra de quando chamar uma pessoa.
