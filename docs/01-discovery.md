# 1. Discovery: quem entrevistar e o que medir

> **O princípio:** não começo escolhendo ferramenta. Começo medindo o processo como ele é
> hoje, por dois motivos: sem linha de base não dá para provar ganho nenhum depois, e é a
> medição que mostra **onde** a automação compensa — que quase nunca é onde parece.

A frase do enunciado tem dois verbos: *"alguém **confere** e **digita** os preços"*.
A tentação é automatizar o segundo, porque é o visível. Mas digitar 104 linhas leva uma
hora ruim e acaba; **conferir** é julgamento, não tem fim, e é onde mora o prejuízo —
um preço errado que passa vira margem perdida em cada unidade vendida até alguém notar.

Todo o discovery é desenhado para descobrir **qual dos dois custa mais**, em vez de supor.

Prazo realista: **uma semana**.

---

## Quem entrevistar

Em ordem de valor. Os três primeiros são obrigatórios.

### 1. Quem digita hoje — comprador, assistente de compras ou cadastro

A pessoa que faz é quem sabe onde trava. Mas **não começo com entrevista: começo com
observação.** Peço para ela processar uma tabela real enquanto eu assisto e cronometro,
sem ajudar e sem interromper.

Entrevista depois do que eu vi:

- Quanto tempo leva uma tabela, do e-mail até o preço estar no sistema?
- Em que ponto você **para**? O que te faz abrir o WhatsApp do representante?
- Quais fornecedores são os piores, e por quê?
- O que exatamente você **confere**? Confere contra o quê — a tabela antiga, o pedido, o sistema?
- Me conta um erro que você pegou. E um que passou.
- Quando você está em dúvida sobre um preço, o que você faz?
- O que você faz com errata, promoção, "sob consulta" e item que saiu de linha?

> Observar vale mais que perguntar: quase ninguém descreve corretamente o próprio
> processo, e as exceções — que são o trabalho de verdade — só aparecem quando acontecem.

### 2. Quem confere e aprova — gerência de compras

- O que te faz **rejeitar** um cadastro que chegou pronto?
- Que autonomia a pessoa tem? Até que diferença ela resolve sozinha?
- Que erro de preço já chegou no cliente? O que custou, em dinheiro e em desgaste?
- Quando o fornecedor reajusta fora do combinado, como vocês descobrem?

### 3. Quem usa o preço depois — vendas, orçamentista, loja

**É aqui que se descobre o valor do projeto**, e é a entrevista que mais gente pula.

- Você já fez orçamento com preço desatualizado? Com que frequência?
- Quanto tempo você espera por um preço que ainda não está no sistema?
- Com que frequência você pede preço de item que não está cadastrado?
- O que acontece com um orçamento aberto quando o preço muda?

Lembrando a condição impressa no próprio PDF do case: **produção em 45 dias úteis**.
Uma venda de janeiro é entregue em março. A defasagem de preço não é um detalhe de
cadastro — é margem.

### 4. Quem cuida do sistema — TI ou responsável pelo ERP

Uma pergunta aqui **muda o desenho inteiro da solução**:

- Qual sistema recebe os preços? Ele aceita **importação**? Em que formato exato?
- Tem API? Quem tem permissão para escrever preço?
- Existe **histórico** de preço, ou o novo sobrescreve o antigo?
- Como é a chave do item: código do fornecedor, SKU interno, os dois? Quem mantém o de-para?

> Se o sistema não aceita importação, entregar uma planilha troca "digitar olhando o PDF"
> por "digitar olhando o Excel", e o ganho cai pela metade. Esta é a primeira coisa que
> eu perguntaria, inclusive antes de escrever código.

### 5. Financeiro ou controladoria

- O preço de compra alimenta a formação do preço de venda? Como?
- Erro de preço de compra aparece onde — no fechamento, na margem, nunca?

### 6. Um ou dois fornecedores, se houver abertura comercial

A pergunta mais barata do discovery, e a de maior retorno:

> **"Vocês conseguem mandar essa tabela em Excel ou CSV?"**

Às vezes o melhor pipeline de IA é um telefonema. Fornecedor que manda planilha sai
inteiro do problema. Fazer essa pergunta antes de construir é o que separa automação de
processo de entusiasmo com tecnologia.

---

## O que medir

Tudo abaixo é **linha de base**: medido antes, os mesmos números viram o ROI depois.

### Volume e forma

| Medida | Por que importa |
|---|---|
| Quantos fornecedores mandam tabela, e com que periodicidade | Define se o problema é escala ou profundidade |
| Linhas (SKU × variação) por tabela e por mês | O denominador de todo o resto |
| Quantos PDFs são **texto nativo** vs **escaneados** | Decide quanto de IA o projeto vai pagar por mês |
| Quantos formatos **de fato distintos** | Talvez 3 formatos cubram 80% do volume — muda a ordem de construção |

### Tempo

| Medida | Por que importa |
|---|---|
| Minutos por tabela, separando **baixar / conferir / digitar** | Mostra qual dos dois verbos é o gargalo real |
| **Lead time**: chegada do e-mail → preço válido no sistema | É o número que a diretoria entende |
| Retrabalho: quantas vezes a mesma tabela é mexida de novo | Mede o custo escondido |

### Qualidade — o lado que ninguém mede

| Medida | Por que importa |
|---|---|
| Erros por 100 linhas hoje | Define a meta e justifica a conferência |
| **Como o erro é descoberto** — cliente reclamou? fechamento? nunca? | Se a resposta for "nunca", o problema é maior do que parece |
| Tempo até a detecção | Erro barato é o que se acha rápido |
| Custo por erro: margem perdida, pedido refeito, desgaste | Transforma o projeto em dinheiro |

### Exceções — o que a automação **não** vai resolver sozinha

| Medida | Por que importa |
|---|---|
| % de linhas que exigem julgamento (errata, promoção, sob consulta, fim de linha) | É o tamanho da fila humana que vai sobrar |
| Dúvidas que viram e-mail ao fornecedor, por tabela | Mede o atrito com o fornecedor |

---

## Como medir sem instrumentar nada

Duas técnicas que dão números confiáveis em duas semanas, sem projeto de TI:

**Planilha de bordo.** Quem digita anota, por tabela: horário de início, horário de fim,
quantas dúvidas teve, quantas vezes recorreu ao fornecedor. Duas semanas bastam para
tempo e atrito.

**Reprocessamento cego do passado.** Pego 10 tabelas já processadas e comparo o que está
no sistema hoje contra o PDF original, linha a linha. Isso dá a **taxa de erro real
imediatamente**, sem esperar o próximo mês e sem depender da memória de ninguém — e, de
quebra, produz o conjunto de teste para validar qualquer automação depois.

---

## Hipóteses que eu levaria para validar

Declaradas como hipóteses, não como conclusões — o discovery existe para derrubá-las:

1. **O gargalo não é digitar, é conferir e esperar.** O tempo de teclado é pequeno perto do
   tempo de dúvida e do tempo parado.
2. **Poucos fornecedores concentram a maior parte do volume.** Automatizar os 3 maiores
   resolve a maior parte do problema; os outros podem continuar manuais por um bom tempo.
3. **Parte dos erros nunca é descoberta.** Se ninguém confere contra a tabela anterior,
   um reajuste fora do combinado passa despercebido.
4. **Algum fornecedor já consegue mandar Excel** e ninguém pediu.
5. **O trabalho não acaba na planilha.** Acaba quando o preço está no sistema, e essa
   última etapa é invisível para quem só olha o PDF.

---

## O que sai do discovery

- Linha de base de tempo, erro e lead time, por fornecedor.
- Ranking de fornecedores por volume × dificuldade → **ordem de construção**.
- A resposta sobre o sistema de destino → define se a entrega é planilha ou importação.
- O conjunto de teste (tabelas antigas + gabarito) para validar a automação.
- A lista de exceções reais, que vira a regra de quando chamar uma pessoa.
