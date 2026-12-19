# 3. Resumo das ferramentas usadas

> Critério de escolha: a menor ferramenta que resolve, preferindo o que é auditável e
> barato de rodar todo mês. Nada aqui exige licença, conta paga ou plataforma.

## Linguagem e bibliotecas

| Ferramenta | Para quê | Por que esta |
|---|---|---|
| **Python 3.12** | Todo o protótipo | Ecossistema de PDF e planilha é o melhor disponível |
| **pdfplumber** | Ler páginas com texto nativo: palavras com coordenadas, linhas e retângulos vetoriais | Dá acesso à **geometria**, não só ao texto. É o que permite reconstruir colunas e detectar preço riscado |
| **pypdf** | Isolar a página escaneada para enviar à IA e ler os streams de imagem | Leve, e é o que o cache usa para identificar a página |
| **openpyxl** | Gerar o .xlsx com as abas, formatos de moeda, cores e validação de dados | Escreve a planilha sem precisar de Excel instalado |
| **FastAPI + Uvicorn** | Interface local: upload, progresso ao vivo, download | Servidor pequeno, sem build e sem framework de frontend |
| **pytest** | 19 testes | — |

Dependências de produção: **três** (`pdfplumber`, `pypdf`, `openpyxl`). A interface
acrescenta mais duas, e são opcionais: a extração roda inteira pela linha de comando.

## IA

| Item | Escolha | Por quê |
|---|---|---|
| Modelo | **Claude Haiku** primeiro, escalando para **Sonnet** | O barato resolve a maioria; o caro só entra quando a validação reprova a saída |
| Acesso | **API do Claude por HTTP puro** (`urllib`), sem SDK | Zero dependência a mais, e deixa explícito no código o que é enviado |
| Formato de saída | **Tool use com JSON Schema** | O modelo preenche um esquema fixo. Elimina "remontar tabela com regex" em cima de texto livre |
| Onde entra | Página escaneada (visão) e notas em linguagem natural (texto) | 2 de 6 etapas; as outras 4 são código |
| Controle de custo | Cache por hash do conteúdo da página | A mesma página nunca é paga duas vezes |

**O que não é IA:** extração de páginas com texto nativo, detecção de preço riscado,
normalização, aplicação de errata, toda a validação, o diff mensal e a geração da
planilha. Nenhum número passa por modelo para ser calculado ou corrigido.

## Frontend da interface

HTML, CSS e JavaScript **sem framework e sem build**. Progresso ao vivo por
**Server-Sent Events**, que é o mecanismo nativo do navegador para isso. A paleta da tela
é a mesma da planilha gerada, para os dois artefatos falarem a mesma língua.

## O que eu consideraria e descartei

| Descartado | Motivo |
|---|---|
| **OCR (Tesseract)** na página escaneada | Devolve texto solto, que eu teria de reagrupar em tabela por heurística. A IA com visão devolve **JSON no esquema que eu pedi**. Mais confiável, e usado em 1 página só |
| **LLM lendo o PDF inteiro** | Pagaria para ter menos precisão onde o código dá o número exato, e abriria espaço para alucinação em 104 preços |
| **Plataforma no-code / RPA** | Caixa-preta difícil de testar, e o valor aqui está em regras de validação auditáveis |
| **Banco de dados** | Prematuro para protótipo. A planilha **é** a interface com quem confere |
| **Framework de frontend** | Uma página não justifica build, bundle e dependências |

## Desenvolvimento

Claude Code como par de programação, em sessão versionada no git. O ambiente de
desenvolvimento não tinha acesso à internet, então as duas respostas de IA em `cache/`
seguem exatamente o esquema que a API devolve, mas foram produzidas durante o
desenvolvimento, não por chamada de API — o campo `origem` de cada arquivo diz isso.
Com `ANTHROPIC_API_KEY` definida, `--sem-cache` força as chamadas reais.

## Como rodar

```bash
pip install -r requirements.txt

# linha de comando
python extrair.py input/tabela.pdf -o saida/precos_extraidos.xlsx

# diff contra a tabela do mês passado
python extrair.py input/tabela.pdf -o saida/nova.xlsx --anterior saida/anterior.xlsx

# interface local
python -m app.servidor            # http://127.0.0.1:8000

# testes
pytest tests/                     # 19 testes, 104/104 preços contra gabarito manual
```
