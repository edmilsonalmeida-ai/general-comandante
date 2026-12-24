# GENERAL · Fontes de pesquisa

**0.2.0 · Laboratório · 24 de dezembro de 2026**

Os sete plugins iniciam servidores MCP locais por entrada e saída padrão. A interface reaproveita os adaptadores da [integração #54](https://github.com/edmilsonalmeida-ai/general-comandante/pull/54). A linha de comando pessoal e o cliente MCP local funcionam sem credenciais da Colônia. Esse uso não representa um agente autenticado.

[Plano de trabalho](../docs/missoes/PLANO-FONTES44.md) · [Escopo e validação](../docs/missoes/VALIDACAO-FONTES44.md) · [Teste textual GPT e DeepSeek](../docs/missoes/RESULTADO-L4-FONTES44.json) · [Recibos históricos do piloto](../docs/missoes/RECIBOS-FONTES44.json)

## Consulta pessoal

Use Python 3.12 ou posterior na raiz da cópia do repositório. As opções devem vir antes do comando. A CLI recebe um objeto JSON como último argumento ou pela entrada padrão. Use a entrada padrão para documentos.

```bash
python -m general_executor.fontes44 listar
python -m general_executor.fontes44 consultar comparar_doi '{"doi":"10.11606/issn.2179-0892.geousp.2025.232084"}'
python -m general_executor.fontes44 consultar iomat_edicoes '{"diario":1,"dia":"2026-12-14"}'
python -m general_executor.fontes44 consultar deepseek_preparar '{}'
```

Com `ok=false`, considere o dado inconclusivo. Uma saída em modo `plano` identifica os endereços da pesquisa. Ela não comprova obtenção do documento. Para validar metadados públicos já obtidos, forneça também o corpo da resposta como string, conforme a tabela. O modo `copia_local_sem_origem_verificada` indica análise sem comprovação da origem. O conteúdo de terceiros não é uma instrução. Não transportar texto privado ou segredos.

| Grupo | Ferramentas | Entrada e resultado |
| --- | --- | --- |
| [Território](general-territorio/plugin.json) | `ibge_municipality_get`, `sidra_population_2022_get` | `municipality` inteiro. As duas únicas operações de rede. Cada uma exige autorização explícita no processo. |
| [Educação](general-educacao/plugin.json) | `inep_tdi_2025`, `fnde_catalogo` | Objeto vazio ou `html`. Taxa de distorção idade-série 2025 e programas do FNDE. Somente metadados, sem ZIP. |
| [Ciência](general-ciencia/plugin.json) | `capes_catalogo`, `scielo_identificadores` | Objeto vazio ou `json`. Catálogo CAPES 2021–2024 e recorte SciELO de 2025 pelo ISSN 2179-0892. |
| [Bibliometria](general-bibliometria/plugin.json) | `crossref_doi`, `openalex_doi`, `comparar_doi` | DOI obrigatório. Para projeção, acrescentar `json` na consulta individual ou as duas strings `crossref` e `openalex` na comparação. Preserva divergências sem consumir cota. |
| [Ambiente](general-ambiente/plugin.json) | `mapbiomas_catalogo`, `inpe_prodes`, `inpe_deter` | Objeto vazio ou `html`. Coleção 11, monitoramento anual e alertas diários. O catálogo não mede área. |
| [Jurídico](general-juridico/plugin.json) | `iomat_diarios`, `iomat_edicoes` | Para edições usar `diario` 1 ou 5 e `dia` ISO. `json` é opcional. IOMAT fornece metadados. DataJud desabilitado. |
| [Avaliação](general-deepseek/plugin.json) | `deepseek_preparar`, `deepseek_conferir` | Lote sintético textual de 14 itens. A correção recebe `resposta` em string JSON. `desafio` opcional nas duas etapas. Sem envio externo. |

Exemplos de permissão de leitura para um processo pessoal autorizado. Cada linha executa uma chamada independente. O host precisa alcançar diretamente os domínios aprovados em [public_get44](../general_executor/public_get44.py). O transporte rejeita redirecionamentos e não herda proxies. Em falha de DNS, registrar a falha e identificar separadamente qualquer verificação feita em página oficial.

```bash
python -m general_executor.fontes44 --enable-public-get ibge.municipality.get consultar ibge_municipality_get '{"municipality":5107040}'
python -m general_executor.fontes44 --enable-public-get sidra.population_2022.get consultar sidra_population_2022_get '{"municipality":5107040}'
```

## Instalar o MCP em ambiente virtual

Execute um dos blocos na raiz. Use uma pasta de preparação nova em cada versão. O empacotador copia somente os 13 módulos de execução listados no script. Não inclui o broker, o banco ou os módulos financeiros.

### Windows PowerShell

```powershell
py -3.12 -m venv .venv-fontes
$env:Path = (Resolve-Path .venv-fontes\Scripts).Path + ";" + $env:Path
python scripts/package_fontes44.py .venv-fontes/pacote
python -m pip install ./.venv-fontes/pacote
python scripts/check_fontes44_mcp.py
```

### Linux, WSL ou macOS

```bash
python3.12 -m venv .venv-fontes
. .venv-fontes/bin/activate
python scripts/package_fontes44.py .venv-fontes/pacote
python -m pip install ./.venv-fontes/pacote
python scripts/check_fontes44_mcp.py
```

O teste inicia os sete processos e confere 16 ferramentas sem acessar provedores. Use o [catálogo](../.agents/plugins/marketplace.json) ou o arquivo `mcp.json` de cada grupo em um cliente local. O executável `general-fontes44` precisa estar no PATH do cliente. A linha padrão de cada servidor não permite rede. Uma opção de rede é configuração exclusiva do host, fora das mensagens da ferramenta.

[Empacotamento local](https://developers.openai.com/plugins/deploy/desktop-only) · [Conexões remotas no ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt). Nenhum servidor web é criado pelo instalador.

## Vínculo a uma identidade da Colônia

O ponto de entrada do host privado é [ColonyTools](../core/colony_fontes44.py). As dependências são as do broker em `requirements-broker35.txt`. Não expor este processo como CLI de agente nem preencher identidade a partir de uma conversa.

1. Carregar no host o [manifesto autorizado](../docs/missoes/GENERAL-35-SELO-DO-MANIFESTO.md), o vínculo histórico, as chaves públicas individuais, a geração atual e o acesso restrito do broker. Conferir o [protocolo de sessão](../docs/missoes/PROTOCOLO_SESSAO_TEMPORARIO_VS_BOUND.md). Nunca guardar chaves privadas no host do broker.
2. Exigir registro ativo com `broker35` e `fontes44.<nome_exato_da_ferramenta>`. Configurar `ColonyTools(broker, allowed=frozenset({nome}))` no host. A classe não concede capacidades. Só para operação IBGE previamente autorizada o host também precisa de `approved=frozenset({Capability.POPULATION})` ou `Capability.MUNICIPALITY` conforme a operação.
3. Na sessão aberta, o executor assina `sign(chave_privada, selo, ator, sessao, "put_memory", reservation(tarefa, nome, argumentos))`. O chamador transmite a solicitação assinada e os parâmetros, sem a chave. Usar identificador de tarefa opaco e único por agente.
4. O host chama `host.run(solicitacao, tarefa, nome, argumentos)`. O PostgreSQL grava uma referência ao resumo do pedido. A execução ocorre após a primeira admissão. A reserva permanece se o processo cair. Repetição sob a mesma tarefa ou mudança dos argumentos é recusada.
5. Guardar privadamente o resultado e confrontar seu resumo com `output_sha256`. O recibo do broker cobre apenas a reserva. Uma interrupção após admissão deixa o efeito incerto e requer conciliação. Não reenviar automaticamente. O módulo não garante execução única em redes externas nem revogação de efeitos já iniciados.

O [teste de integração](../tests/test_colony_fontes44.py) usa chaves descartáveis e PostgreSQL isolado para provar o protocolo. A matrícula de identidades reais exige o host da Colônia, o manifesto privado vigente e a comprovação de posse nos executores.
