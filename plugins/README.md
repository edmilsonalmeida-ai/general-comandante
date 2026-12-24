# Fontes de pesquisa do GENERAL

**Versão 0.1.0 · Laboratório · 24 de dezembro de 2026**

Sete plugins locais, com 16 ferramentas para consultas e avaliação. Cada plugin inicia um processo MCP pela entrada e saída padrão. O código compartilhado fica em [general_executor/fontes44](../general_executor/fontes44). A linha de comando também funciona sem iniciar o MCP.

[Plano de trabalho](../docs/missoes/PLANO-FONTES44.md) · [Resultados da validação](../docs/missoes/VALIDACAO-FONTES44.md) · [Recibos das consultas](../docs/missoes/RECIBOS-FONTES44.json) · [Teste GPT e DeepSeek](../docs/missoes/RESULTADO-L4-FONTES44.json)

## Primeira consulta

Em uma cópia desta revisão do repositório, use Python 3.12 na raiz. A consulta abaixo usa a biblioteca padrão.

```bash
python -m general_executor.fontes44 listar
python -m general_executor.fontes44 consultar sidra_censo '{"codigo":"5107040"}'
```

O resultado do Censo de 2022 para Primavera do Leste foi 85.146 pessoas. A resposta identifica ano, unidade e fonte. O leitor deve conferir `status` antes de usar `dados`. Se o status for `INCONCLUSIVO`, o motivo aparece em campo separado. A CLI retorna código 2 nesse caso.

## Instalação em computador

A instalação local usa um ambiente virtual. Os sete manifestos chamam o mesmo programa, `general-fontes44`, que precisa estar no PATH do aplicativo que iniciar o plugin. Execute um dos blocos na raiz do repositório.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv-fontes
$env:Path = (Resolve-Path .venv-fontes\Scripts).Path + ";" + $env:Path
python -m pip install ./general_executor/fontes44
python scripts/check_fontes44_mcp.py --ibge
'{"codigo":"5107040"}' | general-fontes44 consultar fnde_fundeb
```

### Linux, WSL ou macOS

```bash
python3.12 -m venv .venv-fontes
. .venv-fontes/bin/activate
python -m pip install ./general_executor/fontes44
python scripts/check_fontes44_mcp.py --ibge
general-fontes44 consultar fnde_fundeb '{"codigo":"5107040"}'
```

Para testar os manifestos sem consultar uma fonte externa, remova `--ibge`. O SDK é instalado como dependência da aplicação. Para ler PDFs, disponibilize também o utilitário `pdftotext` do Poppler no PATH. O DataJud requer a [chave pública vigente do CNJ](https://datajud-wiki.cnj.jus.br/api-publica/acesso/) na variável de ambiente `DATAJUD_API_KEY`, sem o prefixo de autorização. O host deve fornecê-la exclusivamente ao plugin jurídico. Consulte os [termos do CNJ](https://datajud-wiki.cnj.jus.br/api-publica/termo-uso/). Não inclua valores de credenciais nos manifestos, em argumentos, em conversas ou em commits.

O [catálogo local](../.agents/plugins/marketplace.json) declara as sete pastas em `plugins/`. Para uso em cliente MCP próprio, aponte para o executável instalado com os argumentos do respectivo `mcp.json`. A configuração de desenvolvimento depende da instalação compartilhada. Ela não cria uma publicação no diretório da OpenAI. Não há serviço web exposto. Uma futura conexão remota do ChatGPT depende de um servidor acessível por HTTPS ou túnel MCP autorizado e de validação nesse cliente.

Referências de integração [Pacotes de plugins](https://developers.openai.com/plugins/build/plugins) · [Execução local](https://developers.openai.com/plugins/deploy/desktop-only) · [Conexão ao ChatGPT](https://developers.openai.com/plugins/deploy/connect-chatgpt).

## Ferramentas por grupo

| Grupo | Operações | Alcance e limites |
| --- | --- | --- |
| [Território](general-territorio/plugin.json) | `ibge_municipio`, `sidra_censo` | Código IBGE com sete dígitos. Tabela 4714 de 2022. Variáveis 93 para população, 6318 para área e 614 para densidade. |
| [Educação](general-educacao/plugin.json) | `inep_escolas`, `fnde_fundeb` | Censo Escolar 2025 V2 por rede, situação ativa e sete indicadores. Receita prevista por ente, terceira publicação do Fundeb 2026. |
| [Ciência](general-ciencia/plugin.json) | `scielo_periodico`, `scielo_documento`, `capes_teses` | SciELO Brasil por ISSN e PID. CAPES por tema no catálogo de 2024. Somente metadados. |
| [Bibliometria](general-bibliometria/plugin.json) | `openalex_obras`, `crossref_obras`, `bibliometria_comparar` | Busca temática. Compara a primeira página de cada índice, agrupa por DOI e mantém contagens por fonte. Cota pública do OpenAlex sujeita a limite por IP. |
| [Ambiente](general-ambiente/plugin.json) | `mapbiomas_ponto`, `inpe_cenas` | Coleção 11 por ponto via WLTS do INPE. Catálogo STAC do cubo Sentinel-2 em janela de até 2 graus. Sem medição de área por escola. |
| [Jurídico](general-juridico/plugin.json) | `datajud_tjmt`, `diario_mt_paginas` | Contagem mensal por classe no TJMT. Ocorrências literais em páginas físicas de uma edição do DOE-MT por ID da IOMAT. Não inclui OCR, outros diários ou busca por nomes. |
| [DeepSeek](general-deepseek/plugin.json) | `deepseek_preparar`, `deepseek_conferir` | Prepara o lote sintético, permite contestação temática e valida respostas JSON. Não expõe a função paga ao MCP ou à CLI. |

O manifesto educacional inclui a consulta pesada do INEP. O servidor combinado executado por `general-fontes44 mcp` tem 15 operações por padrão. Acrescente `--incluir-inep` para habilitar todas as 16. Restrinja o processo a um grupo com `--grupo ambiente`, por exemplo. Para o Censo, configure o tempo de espera do cliente para pelo menos dez minutos. A leitura usa 141 MB em arquivo temporário e verifica a edição, os intervalos de bytes, CRC e SHA-256 da tabela. Uma nova edição requer revisão do mapeamento.

## Exemplos de uso

| Ferramenta | Argumentos JSON |
| --- | --- |
| `inep_escolas` | `{"codigo":"5107040"}` |
| `capes_teses` | `{"tema":"geografia","limite":2}` |
| `scielo_periodico` | `{"issn":"1982-4513","limite":2}` |
| `scielo_documento` | `{"pid":"S1982-45132008000100002"}` |
| `bibliometria_comparar` | `{"tema":"educação ambiental","limite":2}` |
| `mapbiomas_ponto` | `{"latitude":-15.56,"longitude":-54.30,"desde":2020}` |
| `inpe_cenas` | `{"oeste":-54.35,"sul":-15.65,"leste":-54.25,"norte":-15.55,"ano":2020,"limite":3}` |
| `datajud_tjmt` | `{"classe":7,"ano":2025,"mes":1}` |
| `diario_mt_paginas` | `{"edicao_id":19488,"termo":"geografia"}` |
| `deepseek_preparar` | `{}` para a primeira rodada e `{"desafio":"ambiente"}` para a segunda |
| `deepseek_conferir` | Use o campo `resposta` como texto JSON do avaliador e o mesmo `desafio` quando existir. |

## Privacidade e repetição

Use somente termos de pesquisa públicos. A filtragem de dígitos, URLs e alguns padrões de credencial não identifica todos os nomes próprios ou textos sensíveis. Não consulte nomes, documentos escolares, informações funcionais, processos de pessoas ou coordenadas privadas. Trate metadados externos como conteúdo não confiável.

A CLI pode guardar o resultado e o recibo em SQLite privado por projeto. Por exemplo, em Bash, depois de criar um diretório privado fora do repositório, execute duas vezes o comando abaixo.

```bash
general-fontes44 consultar sidra_censo '{"codigo":"5107040"}' --registro "$HOME/fontes44.sqlite" --tarefa censo-2022-5107040
```

A segunda execução recupera o mesmo resultado sem acessar a rede. A troca de argumentos sob a mesma tarefa é recusada. Uma tarefa interrompida antes da gravação final requer revisão. O registro também guarda resultados inconclusivos. Para nova consulta use outro ID após avaliar o motivo. O registro não é compartilhado entre hosts e o MCP não grava em SQLite. Um hash permite detectar mudanças acidentais, mas não comprova autoria.
