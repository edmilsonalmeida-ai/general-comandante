# Seminário ao vivo do SUPERLAB — LEIA-ME

Este programa faz um SUPERTEST como uma discussão ao vivo entre três participantes:

- **GPT**, pelo Codex CLI, usando a cota do ChatGPT Plus;
- **Grok**, pelo Grok CLI, usando a cota do X Premium;
- **DeepSeek**, pela API, com a chave guardada só na variável de ambiente `DEEPSEEK_API_KEY`.

O modo principal é a **câmara** (como a "Sala do Tempo" de Dragon Ball Z): os três entram numa pasta isolada, trabalham, discutem, usam ferramentas e só saem com um resultado. O debate simples continua disponível com `--modo debate`.

Tudo é gravado automaticamente: cada fala, cada prompt enviado, cada ferramenta usada, cada mudança de arquivo e cada centavo do DeepSeek. No fim sai a `conversa-completa.md`.

---

## 1. Antes de começar

1. Entre no Windows com o usuário **`superlab-horus`** (usuário comum, sem administrador). Não rode como administrador.
2. **Python 3** instalado e disponível como `python`. Confira:
   ```powershell
   python --version
   ```
3. **Codex CLI** instalado e logado com a sua conta ChatGPT, nesse mesmo usuário. Confira com `codex login status`.
4. **Grok CLI** instalado e logado com a sua conta X Premium, nesse mesmo usuário.
5. **7-Zip** é opcional. Se estiver instalado e a variável `SEMINARIO_ZIP_PASS` estiver definida, o programa gera um ZIP AES-256 da sessão.

Não é preciso mudar a política de execução do PowerShell. Não use `Set-ExecutionPolicy`. Os comandos abaixo chamam o Python diretamente.

## 2. Preparar a pasta

Baixe a pasta `superlab/seminario` do branch `lab/superlab-seminario-ao-vivo-20261230` e abra o PowerShell nela. Por exemplo:

```powershell
cd $HOME\general-comandante\superlab\seminario
```

## 3. Primeiro, o ensaio simulado (sem rede e sem gasto)

O modo `--mock` simula os três participantes. Na câmara, os simulados criam e alteram arquivos, e o DeepSeek simulado usa ferramentas. Serve para ver se tudo funciona no seu PC.

```powershell
python .\seminario.py --mock
```

Para ensaiar o debate simples:

```powershell
python .\seminario.py --mock --modo debate
```

## 4. A sessão ao vivo

A sessão ao vivo chama o DeepSeek e **gasta dinheiro**, dentro do teto. Rode só quando você decidir.

Defina a chave do DeepSeek **somente nesta janela** do PowerShell. Ela some quando a janela fecha:

```powershell
$env:DEEPSEEK_API_KEY = "cole-aqui-a-chave-nova-do-DeepSeek"
```

Se quiser o ZIP protegido, defina também a senha do ZIP, só nesta janela:

```powershell
$env:SEMINARIO_ZIP_PASS = "uma-senha-para-o-zip"
```

Depois rode a câmara ao vivo:

```powershell
python .\seminario.py
```

Para o debate simples ao vivo:

```powershell
python .\seminario.py --modo debate
```

Ao terminar, apague a chave da janela:

```powershell
Remove-Item Env:DEEPSEEK_API_KEY
```

**Use somente dados sintéticos ou públicos. Nunca coloque dados de saúde, exames, senhas ou chaves na missão, na câmara ou no debate.**

## 5. Opções principais

| Opção | O que faz |
| --- | --- |
| `--modo camara` | Modo principal (padrão). |
| `--modo debate` | Debate simples, sem arquivos. |
| `--camara <pasta>` | Pasta da câmara. Padrão: `C:\Users\superlab-horus\SUPERLAB-HORUS\camara\<sessao>`. |
| `--missao <arquivo.md>` | Arquivo usado como `MISSAO.md` quando a câmara é criada. |
| `--tempo-max-min <min>` | Tempo máximo da câmara. Padrão: 60. |
| `--max-turnos <n>` | Máximo de turnos na câmara. Padrão: 30. |
| `--rodadas <n>` | No debate, número inicial de rodadas. O líder vigente pode mudar com DEFINIR_RODADAS. |
| `--lider <gpt\|grok\|deepseek>` | Indica o participante autorizado a usar um extra inicial, se for eleito. O líder é escolhido por votação (seção 13). |
| `--resumo-a-cada <n>` | A cada N rodadas, o líder escreve um resumo parcial. Os turnos seguintes recebem esse resumo mais as falas recentes, em vez do histórico inteiro. A transcrição integral continua guardada. |
| `--teto-usd <valor>` | Teto base do DeepSeek na sessão. Padrão: 0.05. Não aceita mais que 0.05. |
| `--extra-usd <valor>` | Extra liberado pelo líder no início. Padrão: 0. Máximo: 1.00. |
| `--justificativa-extra "..."` | Obrigatória quando o extra é maior que zero. |
| `--max-ferramentas-por-turno <n>` | Máximo de ferramentas que o DeepSeek pode usar num turno. Padrão: 15. |
| `--imagens <arquivo> [...]` | Anexa imagens à sessão (seção 14). |
| `--config <arquivo>` | Outra configuração. |
| `--extra-autorizado-usd <valor>` | Extra máximo que o líder pode liberar nesta sessão, de 0 a 1.00. Padrão: 1.00 (seção 6). |
| `--testemunha <arquivo>` | Testemunha externa do registro, fora da pasta da sessão (seção 16). Pode conter `{sessao}`, trocado pelo nome da pasta da sessão. Também pode ser definida em `testemunha_externa` na configuração. |
| `--registro <pasta>` | Pasta da sessão, usada por `verificar-registro` e por `verify-revoked`. |

Exemplo com resumo parcial a cada 2 rodadas:

```powershell
python .\seminario.py --mock --modo debate --rodadas 4 --resumo-a-cada 2
```

## 6. Orçamento do DeepSeek

- Cada sessão tem um teto base de **US$ 0,05**.
- O líder da sessão pode liberar um extra de até **US$ 1,00**.
- O limite absoluto é **US$ 1,05**. Esse valor está fixo no código e nenhuma opção ou configuração consegue aumentá-lo.
- O teto aparece no início, fica gravado no registro e aparece no topo da `conversa-completa.md`.
- No fim, o programa mostra e grava o **custo real** ao lado do **total reservado**, para você ajustar o teto nas próximas sessões.

Pedir um extra inicial para o caso de `grok` ser eleito líder da rodada 1:

```powershell
python .\seminario.py --extra-usd 0.20 --lider grok --justificativa-extra "mais rodadas para fechar o plugin"
```

**Extra autorizado por sessão.** Pela regra do Edmilson, quem comanda a sessão decide se usa o extra. Esse poder fica limitado ao extra autorizado da sessão, definido com `--extra-autorizado-usd X` (X entre 0 e 1,00; padrão 1,00). O valor aparece na tela no início, fica gravado no evento `inicio` e em cada liberação. O líder pode liberar, com justificativa, até que o extra total chegue a X. Um pedido acima disso é recusado e registrado como `extra_recusado`. O teto absoluto de US$ 1,05 continua valendo. Cada liberação (`extra_liberado`) fica ligada por hash ao turno do líder que a decidiu: os campos `turno_lider_seq`, `turno_lider_hash` e `turno_lider_fala` apontam para esse turno no registro.

```powershell
python .\seminario.py --extra-autorizado-usd 0.20
```

Liberar o extra no meio da sessão: quando o teto for atingido, se a última fala do líder tiver uma linha assim, o extra é aplicado (até US$ 1,00 no total), aparece na tela e fica gravado:

```text
LIBERAR_EXTRA: 0.20 | precisamos de mais testes
```

Como o teto é protegido:

- Antes de cada chamada, o programa reserva o custo do pior caso: os bytes UTF-8 do pedido pelo preço de entrada sem cache, mais `max_tokens` pelo preço de saída. Se o que já foi gasto, mais o reservado, mais esse pior caso passar do teto, a chamada não é enviada.
- Cada ida à API dentro de um turno com ferramentas também passa por essa reserva.
- Os preços precisam ser maiores que zero. Preço negativo, zero ou inválido faz o programa recusar a execução.
- Um `usage` com tokens negativos ou não inteiros é recusado: a reserva integral continua contando, e o caso fica registrado como `orcamento_usage_invalido`.
- Um id de chamada já reservado não pode ser reservado de novo (`orcamento_reserva_duplicada`), para que uma reserva repetida nunca conte uma vez só.
- Os preços ficam na configuração, com a fonte oficial (https://api-docs.deepseek.com/quick_start/pricing, consultada em 30/12/2026) e usam a tarifa de pico, a mais cara. Se os preços estiverem ausentes ou tiverem mais de 30 dias, o programa se recusa a rodar.
- Se o programa cair ou a resposta não chegar depois do envio, a reserva continua contando e a chamada não é repetida.
- Quando a resposta traz o campo `usage`, o custo é acertado por ele.
- O registro é só de acréscimo, com hashes encadeados e trava do sistema. Para conferir se foi alterado:
  ```powershell
  python .\seminario.py verificar-registro --registro .\sessoes\<pasta-da-sessao>
  ```

## 7. A câmara

- A câmara é criada com um `MISSAO.md` que traz o objetivo e os critérios de aceite. Você pode editar esse arquivo antes de rodar, ou passar `--missao`.
- Todos os comandos dos participantes rodam com a câmara como diretório de trabalho.
- Antes de cada turno, o programa grava a árvore de arquivos com os hashes. Depois do turno, grava as mudanças (diff).
- **GPT (Codex):** `codex exec --sandbox workspace-write -c sandbox_workspace_write.network_access=true -c approval_policy="never" -C <camara> --skip-git-repo-check --color never -`, com o prompt pela entrada padrão. Pode editar e rodar comandos na pasta de trabalho, com rede liberada pela configuração `sandbox_workspace_write.network_access=true`, e sem pedir aprovação (`approval_policy="never"`). `--full-auto` não é mais aceito pelo Codex.
- **Grok:** `grok -p <prompt> --output-format streaming-json --cwd <camara> --always-approve`. `--always-approve` aprova as ferramentas sem perguntar. Sem `--sandbox`, o sandbox do Grok fica desligado, que é o padrão, e o acesso é completo, inclusive rede. Se o prompt passar de 20.000 caracteres, o programa usa `grok --prompt-file <arquivo> ...` para não estourar o limite da linha de comando do Windows.
- **DeepSeek:** tem ferramentas executadas pelo próprio programa, sempre dentro da câmara: `executar_comando` (PowerShell no Windows, `sh` nos demais, com tempo limite), `ler_arquivo`, `escrever_arquivo`, `listar_arquivos`, `buscar_web` e `abrir_url`. Caminhos que saem da câmara são recusados. Ele também recebe a transcrição e um instantâneo da câmara: árvore de arquivos, diffs e testes desde o último turno dele.
- Se houver um `comando_teste` na configuração, ele roda na câmara depois de cada turno e a saída fica gravada.
- O líder encerra a sessão escrevendo, numa fala ou num arquivo da câmara:
  ```text
  SAIR_DA_CAMARA: <motivo>
  ```
- Paradas obrigatórias: o orçamento, o tempo máximo (`--tempo-max-min`) e o máximo de turnos (`--max-turnos`).
- Um participante que falha ou estoura o tempo do turno fica registrado como `FALHOU`, e a sessão continua. Não há nova tentativa.

## 8. Onde ficam os resultados

Cada sessão cria uma pasta em `superlab\seminario\sessoes\`, com nome `simulado-...` ou `aovivo-...`:

- `sessao.jsonl`: o registro completo, com falas, prompts, saídas brutas, ferramentas, diffs e orçamento;
- `conversa-completa.md`: a conversa inteira, palavra por palavra e em ordem, com um resumo no topo para preencher;
- `manifest.json`: os hashes SHA-256 dos arquivos;
- `produto-camara.zip`: o conteúdo final da câmara (só no modo câmara);
- `seminario-sessao.zip`: o pacote AES-256, se o 7-Zip e a senha estiverem disponíveis.
- `sessao.cabeca.json`: a cabeça do registro (quantidade de registros e último hash).

**Senha do ZIP.** A senha nunca vai na linha de comando do 7-Zip, onde poderia aparecer na lista de processos. O 7-Zip é chamado com `-p` sem valor e lê a senha da entrada padrão (um pipe). Depois, `7z l -slt` confere que todas as entradas estão cifradas. Se essa conferência falhar, o ZIP é apagado e refeito com a senha gravada num arquivo temporário de permissão restrita (0600), fora da pasta da sessão, que é apagado logo em seguida; também nesse caso a senha chega ao 7-Zip pela entrada padrão, redirecionada do arquivo.

A câmara em si fica em `C:\Users\superlab-horus\SUPERLAB-HORUS\camara\<sessao>`, ou na pasta passada em `--camara`.

Antes de exportar, o programa procura o valor da chave e da senha do ZIP nos arquivos. Se encontrar, a exportação é abortada. A chave nunca é gravada, e o cabeçalho de autorização não entra no registro.

## 9. Provar que a chave foi revogada

Depois de revogar a chave no painel do DeepSeek, coloque a chave revogada na variável e rode, apontando para a pasta da sessão encerrada:

```powershell
python .\seminario.py verify-revoked --registro .\sessoes\<pasta-da-sessao>
```

A verificação só é aceita **depois do fim da sessão** (o registro precisa ter o evento `fim`) e exige `--registro`. O programa faz uma única chamada. Se a resposta for **401**, a revogação fica confirmada. Qualquer outra resposta significa que a revogação não foi confirmada. Somente a resposta **401** é acrescentada ao registro da sessão como evento `verificacao_revogacao`, com `custo_usd` igual a 0 e `revogada` verdadeiro. Qualquer outro status ou erro de rede gera `revogacao_nao_comprovada`, com custo e uso desconhecidos. Uma resposta **200** é um **ALERTA**: a chave ainda está ativa.

## 10. Como me mandar o resultado

1. Pegue o `seminario-sessao.zip` (ou, se não houver ZIP, os arquivos `conversa-completa.md`, `sessao.jsonl`, `manifest.json` e `produto-camara.zip`) da pasta da sessão.
2. Envie para a pasta **SECRETARIA/HORUS** do seu Google Drive.
3. Me avise no chat. Eu baixo, confiro, audito e te devolvo o resumo com a conversa completa.

## 11. Regras de segurança

- Rode somente como o usuário `superlab-horus`.
- Nunca aponte a câmara para uma pasta com dados pessoais. O programa recusa a raiz do disco e a pasta do perfil, mas a escolha da pasta é sua.
- Não mude a política de execução do PowerShell.
- Não desligue o Smart App Control.
- Use somente dados sintéticos ou públicos. Nenhum dado de saúde.
- A chave do DeepSeek fica só na variável de ambiente da janela. Nunca a coloque em arquivo, no GitHub ou no chat.
- Os participantes têm acesso completo a ferramentas, inclusive rede, dentro da câmara. Por isso a pasta precisa ser dedicada e sem dados pessoais.
- Custos: teto base de US$ 0,05, extra do líder até US$ 1,00, limite absoluto de US$ 1,05.

## 12. Testes

```powershell
python -m unittest test_seminario -v
```

Os testes usam somente o modo simulado.

## 13. Liderança por mérito e rodízio

A liderança é decidida em cada rodada, por mérito: vence **a melhor proposta ou ideia, sustentada por evidências**.

1. Na abertura, cada participante apresenta uma proposta. Depois, todos votam para escolher o líder da rodada 1.
2. Ao fim de cada rodada, se ainda houver uma próxima rodada, cada participante escreve numa linha própria:
   ~~~text
   VOTO_LIDER: <nome> | <justificativa pelos critérios>
   ~~~
   Use os nomes `gpt`, `grok` ou `deepseek`. Não é permitido votar em si mesmo. Voto sem justificativa, voto duplicado, voto em nome desconhecido e voto de participante que falhou são descartados.
3. Em caso de empate, vence quem fez a contribuição com evidência mais recente. Para deixar isso claro, escreva `EVIDENCIA: <prova>` numa linha própria. Se ainda houver empate, continua o líder atual, se ele puder continuar; caso contrário, vale a ordem dos participantes.
4. **Ninguém lidera mais de 3 rodadas consecutivas.** Quem completou 3 fica impedido na 4ª. Os votos para ele são descartados e vence o próximo colocado entre os elegíveis. Na rodada seguinte, ele volta a poder ser eleito. Esse limite está fixo no código.

Somente enquanto lidera, o participante pode:
- definir o número de rodadas: `DEFINIR_RODADAS: <total>` (sem ultrapassar o máximo de turnos da câmara);
- liberar orçamento extra: `LIBERAR_EXTRA: <valor> | <justificativa>`, dentro do teto;
- definir o nível de outro participante: `DEFINIR_NIVEL: <participante> | <modelo/esforco>`;
- encerrar a câmara: `SAIR_DA_CAMARA: <motivo>`.

`--lider` e o campo `lider` não escolhem mais o líder por conta própria. Eles indicam qual participante poderia usar um extra inicial pedido com `--extra-usd`; esse extra só é liberado se esse participante for eleito para a rodada 1.

Cada voto, justificativa, apuração, impedimento e troca de liderança aparece na tela durante a sessão e fica gravado em `sessao.jsonl` e em `conversa-completa.md`.

As propostas e votações são chamadas adicionais e também contam no orçamento do DeepSeek. Elas não contam como turnos de trabalho no limite `--max-turnos`. Para economizar, não há votação depois da última rodada. Para voltar ao comportamento antigo, com líder fixo, coloque `"lideranca": {"eleicao": false}` na configuração.

## 14. Força máxima

Cada participante decide quais ferramentas e qual nível de modelo e esforço usar. A câmara apenas deixa os recursos disponíveis; ninguém é obrigado a usar o nível máximo.

A seção `niveis`, em `seminario_config.json`, define o padrão de cada participante e os modelos e esforços permitidos:

| Participante | Padrão | Opções configuradas |
| --- | --- | --- |
| GPT (Codex) | `gpt-6.2-sol/high` | `gpt-6.2-sol`, `gpt-6.3-astra`, `gpt-6.1-terra`; esforços `low`, `medium`, `high`, `xhigh`, `max`, `ultra` |
| Grok | `grok-4.6/high` | `grok-4.7`, `grok-4.6`, `grok-4.5`; esforços `low`, `medium`, `high`, `xhigh` |
| DeepSeek | `deepseek-flash/none` | `deepseek-flash`, `deepseek-reasoner`, `deepseek-v4-pro`; esforços `none`, `low`, `high`, `max` |

O participante pede outro nível numa linha própria:
~~~text
PEDIR_NIVEL: <modelo/esforco>
~~~
O pedido vale a partir do próximo turno dele. Sem pedido, continua o nível atual. Pedidos para modelos ou esforços fora da lista são recusados. Cada escolha e o nível usado em cada turno ficam no registro e na transcrição. Se um nível mais caro do DeepSeek não couber no orçamento, ele volta ao padrão, e isso também é registrado. A reserva de pior caso continua obrigatória antes de cada chamada.

- Codex recebe `--model <modelo>` e `-c model_reasoning_effort="<esforco>"`.
- Grok recebe `--model <modelo>` e `--reasoning-effort <esforco>`. Use somente modelos incluídos na assinatura; não configure modelos de terceiros que gastem crédito pré-pago.
- A disponibilidade de cada modelo e de cada esforço depende da versão do CLI e da conta. Confira no seu PC.
- O nome `deepseek-reasoner` foi desativado pela DeepSeek em 24/07/2026. Nesta configuração, ele é enviado como `deepseek-flash` com o modo de raciocínio ligado (`thinking`). O `deepseek-v4-pro` custa mais: US$ 1,32 por milhão de tokens de entrada e US$ 3,96 por milhão de saída, na tarifa de pico consultada em 30/12/2026. Quando há ferramentas, o campo `reasoning_content` é devolvido à API nas chamadas seguintes.

### Imagens e documentos

Coloque imagens na câmara ou passe arquivos pela linha de comando:
~~~powershell
python .\seminario.py --camara C:\Users\superlab-horus\SUPERLAB-HORUS\camara\teste --imagens C:\Users\superlab-horus\SUPERLAB-HORUS\entrada\figura1.png C:\Users\superlab-horus\SUPERLAB-HORUS\entrada\figura2.jpg
~~~
As imagens externas são copiadas para `anexos/` dentro da câmara. São aceitos PNG, JPG, GIF e WEBP. A seção `imagens` define se a câmara procura imagens automaticamente e quantas entram por turno (padrão: 8).

- O Codex recebe as imagens anexadas com `--image=<arquivo>`.
- O Grok recebe os caminhos das imagens e pode abri-las com as ferramentas dele. Não foi confirmado um parâmetro próprio do Grok CLI para anexar imagens no modo não interativo.
- O DeepSeek recebe a ferramenta `descrever_imagem`, que devolve metadados e o texto reconhecido pelo Tesseract. Ele também tem `ler_documento` (PDF, TXT, MD, CSV, JSON e DOCX) e `criar_imagem`, que salva um SVG e tenta gerar o PNG com cairosvg ou Inkscape.
- O `produto-camara.zip` inclui todo o conteúdo final da câmara, inclusive as imagens anexadas e as geradas.

### Instalações opcionais

O programa continua funcionando só com a biblioteca padrão do Python. Se faltar uma ferramenta opcional, ele informa isso e continua.

~~~powershell
python -m pip install --user Pillow matplotlib pypdf
~~~

| Recurso | Para que serve | Instalação no Windows |
| --- | --- | --- |
| Pillow | Criar e editar imagens | `python -m pip install --user Pillow` |
| matplotlib | Criar gráficos | `python -m pip install --user matplotlib` |
| pypdf | Ler PDF sem Poppler | `python -m pip install --user pypdf` |
| Poppler (`pdftotext`) | Ler PDF | Instale o Poppler para Windows e deixe a pasta `bin` disponível no PATH da janela |
| Tesseract | OCR em imagens | Instale o Tesseract para Windows e deixe o executável disponível no PATH da janela |
| cairosvg ou Inkscape | Converter SVG em PNG | `python -m pip install --user cairosvg` (pode exigir bibliotecas Cairo) ou instalar o Inkscape |
| 7-Zip | ZIP AES-256 da sessão | Use uma versão portátil ou instalada, com `7z.exe` disponível |

Se um instalador pedir privilégios de administrador, prefira uma versão portátil.

## 15. Conectores MCP (opcional)

Nenhum conector vem ligado. Configure somente os que quiser.

### Regras obrigatórias

- Nunca conecte o projeto Neon `wandering-dream-30529528` nem qualquer coisa do **CoorDIA**.
- Nunca grave tokens em arquivos, no GitHub ou no chat. Use variáveis de ambiente definidas somente na janela do PowerShell.
- Não dê acesso a pastas pessoais nem a dados de saúde.
- A câmara continua sendo o diretório de trabalho.

### Token recomendado do GitHub

Use o servidor MCP oficial do GitHub (https://github.com/github/github-mcp-server). Crie um **fine-grained personal access token**, com validade curta, acesso **somente leitura** e limitado ao repositório do laboratório, `edmilsonalmeida-ai/general-comandante`. Baixe o executável oficial `github-mcp-server.exe` e deixe-o no PATH da janela.

~~~powershell
$env:GITHUB_PERSONAL_ACCESS_TOKEN = "cole-aqui-o-token-somente-leitura"
python -m pip install --user mcp-server-fetch
~~~

O segundo recomendado é o servidor de leitura de páginas **mcp-server-fetch**, restrito a sites de documentação. Outra opção para documentação é o Context7 (`npx -y @upstash/context7-mcp`).

### Codex (GPT)

Edite `C:\Users\superlab-horus\.codex\config.toml`:
~~~toml
[mcp_servers.github]
command = "github-mcp-server"
args = ["stdio", "--read-only"]
env_vars = ["GITHUB_PERSONAL_ACCESS_TOKEN"]

[mcp_servers.documentacao]
command = "python"
args = ["-m", "mcp_server_fetch", "--allowed-hosts", "docs.python.org", "learn.microsoft.com", "docs.github.com"]
~~~
Também é possível adicionar pela linha de comando:
~~~powershell
codex mcp add documentacao -- python -m mcp_server_fetch --allowed-hosts docs.python.org
codex mcp list
~~~
Documentação: https://developers.openai.com/codex/mcp

### Grok CLI

Edite `C:\Users\superlab-horus\.grok\config.toml`:
~~~toml
[mcp_servers.github]

command = "github-mcp-server"
args = ["stdio", "--read-only"]

[mcp_servers.documentacao]
command = "python"
args = ["-m", "mcp_server_fetch", "--allowed-hosts", "docs.python.org", "learn.microsoft.com", "docs.github.com"]
~~~
Pela linha de comando, para um servidor sem token:
~~~powershell
grok mcp add documentacao -- python -m mcp_server_fetch --allowed-hosts docs.python.org
grok mcp list
grok mcp doctor
~~~
Não passe o token diretamente no comando `grok mcp add -e ...`, porque o valor pode ficar salvo na configuração. Documentação: https://docs.grok.com/build/features/mcp-servers

### DeepSeek, pelo seminario.py

Na configuração do seminário, `mcp_servers` começa vazio. Para ligar os conectores, copie a configuração e edite a cópia:
~~~powershell
Copy-Item .\seminario_config.json .\seminario_config_mcp.json
~~~
Troque a lista `mcp_servers` da cópia por:
~~~json
"mcp_servers": [
  {
    "nome": "github",
    "comando": ["github-mcp-server", "stdio", "--read-only"],
    "env_vars": ["GITHUB_PERSONAL_ACCESS_TOKEN"],
    "timeout_s": 60
  },
  {
    "nome": "documentacao",
    "comando": ["{python}", "-m", "mcp_server_fetch", "--allowed-hosts", "docs.python.org", "learn.microsoft.com", "docs.github.com"],
    "timeout_s": 60
  }
]
~~~
Depois rode com `--config .\seminario_config_mcp.json`.

O programa inicia somente servidores stdio, na pasta da câmara; faz a inicialização do MCP, chama `tools/list` (inclusive as páginas seguintes) e oferece as ferramentas ao DeepSeek. Cada chamada é registrada. No fim, mesmo em caso de erro, os servidores são encerrados. As chamadas seguintes do DeepSeek continuam sujeitas ao orçamento e ao limite de ferramentas por turno.

Campos opcionais: `ferramentas_permitidas`, `ferramentas_bloqueadas`, `habilitado`, `obrigatorio`, `timeout_inicio_s`, `timeout_s` e `env` (somente valores sem segredo). No modo `--mock`, nenhum servidor MCP é iniciado, mesmo com `"iniciar_no_mock": true`. As ferramentas listadas em `ferramentas_simuladas` (ou em `ferramentas_permitidas`) aparecem para o DeepSeek simulado, e cada chamada devolve uma resposta `[SIMULADO]`, registrada como `mcp_chamada`.

**Ambiente dos subprocessos.** Todos os subprocessos (Codex, Grok, comandos do DeepSeek, comando de teste, programas auxiliares, servidores MCP e 7-Zip) recebem só um ambiente mínimo: `PATH`, `SystemRoot`, `TEMP`, `TMP`, `HOME`, `USERPROFILE`, `APPDATA`, `LOCALAPPDATA`, `LANG` e `PYTHONIOENCODING`. Todo o resto fica de fora, inclusive chaves, tokens e senhas. Os logins do Codex e do Grok ficam nas pastas do perfil (`APPDATA`, `LOCALAPPDATA`, `USERPROFILE`), que continuam disponíveis. A única exceção são as variáveis listadas em `env_vars` de um servidor MCP, repassadas só a esse servidor. Por isso, se o Codex ou o Grok precisarem de um token para os próprios conectores, configure-o no arquivo de configuração do próprio CLI, e não por variável de ambiente herdada. A exportação procura a chave do DeepSeek, a senha do ZIP e os tokens antes de gerar os arquivos.

Ao terminar:
~~~powershell
Remove-Item Env:GITHUB_PERSONAL_ACCESS_TOKEN
~~~


## 16. Correções da auditoria (versão 1.3.0)

1. **Modo simulado.** Com `--mock`, `executar_comando` não chama o shell, `buscar_web` e `abrir_url` não acessam a rede, o `comando_teste` da câmara não roda, os programas auxiliares (pdftotext, tesseract, conversores) não são chamados e nenhum servidor MCP é iniciado. Tudo isso é simulado e registrado como `[SIMULADO]`.
2. **Ambiente mínimo** para todos os subprocessos (seção 15).
3. **Preços e uso.** Preços precisam ser maiores que zero; `usage` negativo ou não inteiro é recusado; id de chamada repetido é recusado (seção 6).
4. **Extra autorizado.** O líder decide o extra, até `--extra-autorizado-usd` (padrão 1,00), e cada liberação fica ligada por hash ao turno do líder (seção 6).
5. **Links simbólicos e junções.** Ao ler o estado da câmara, listar arquivos e gerar `produto-camara.zip`, links simbólicos e junções nunca são seguidos. Eles são pulados e registrados como `link_ignorado`. A verificação usa `os.lstat` e confere se o caminho real continua dentro da câmara.
6. **Acesso à web do DeepSeek.** Só `http` e `https`. O host é resolvido antes da conexão, e endereços privados, locais (loopback), link-local, de metadados da nuvem e reservados são recusados. A conexão é feita direto ao IP já conferido. Cada redirecionamento passa pela mesma verificação, com no máximo 3 redirecionamentos.
7. **Verificação do registro.** `verificar-registro` falha se o arquivo de cabeça (`sessao.cabeca.json`) sumiu, se o registro está vazio mas a cabeça existe, ou se a cabeça não bate com o fim do registro. Com uma testemunha externa (`--testemunha`), que guarda a quantidade de registros e o último hash fora da pasta da sessão, a verificação também falha se o registro foi revertido para um ponto anterior ao da testemunha, se diverge dela ou se a testemunha sumiu.

   ```powershell
   python .\seminario.py --testemunha C:\Users\superlab-horus\SUPERLAB-HORUS\testemunhas\{sessao}.json
   python .\seminario.py verificar-registro --registro .\sessoes\<pasta-da-sessao> --testemunha C:\Users\superlab-horus\SUPERLAB-HORUS\testemunhas\<pasta-da-sessao>.json
   ```

   Sem testemunha, uma reversão que também reescreva a cabeça de forma coerente não é detectada. Por isso a testemunha é fortemente recomendada nas sessões ao vivo e exigida por padrão desde a versão 1.4.0 (seção 17).
8. **Senha do ZIP** fora da linha de comando (seção 8).
9. **Revogação** registrada na sessão, com custo zero, só depois do fim (seção 9).
10. **Prazo.** O tempo máximo da câmara vale também dentro das operações longas. Cada chamada de CLI, da API, de ferramenta, de MCP, de teste ou auxiliar recebe como tempo limite o menor valor entre o seu próprio limite, o tempo restante do turno e o tempo restante da sessão. Se o prazo já acabou, a operação nem começa.
11. **Conversa completa.** `conversa-completa.md` inclui todas as falas e também as etapas intermediárias dos turnos do DeepSeek com ferramentas (`deepseek_etapa`), com o texto e as ferramentas pedidas em cada etapa, além das chamadas MCP.

## 17. Correções da segunda auditoria (versão 1.4.0)

1. **Liquidação duplicada.** Se a mesma chamada for liquidada uma segunda vez, o programa registra `orcamento_liquidacao_duplicada`, congela o orçamento e interrompe a sessão. Um orçamento congelado não aceita novas reservas, liquidações nem liberações de extra.
2. **Evento inicial obrigatório.** O primeiro evento do registro precisa ser `inicio`, com o identificador da sessão (`sessao_id`) e o hash de gênese (`hash_genese`). Um registro vazio ou sem esse evento falha na verificação, mesmo sem testemunha. As imagens e os conectores MCP só são preparados depois desse evento.
3. **Testemunha nas sessões ao vivo.** A testemunha externa é fortemente recomendada. Para rodar ao vivo, informe `--testemunha <arquivo>`. Sem ela, o programa mostra um aviso e recusa a sessão, a menos que você passe `--sem-testemunha` explicitamente, aceitando o risco.
4. **Revogação.** Somente HTTP 401 comprova a revogação e registra custo zero (seção 9).
5. **Endereço fixo do DeepSeek.** O programa só envia a chave para `https://api.deepseek.com` na porta 443. Qualquer outro endereço na configuração é recusado antes de iniciar a sessão. A conexão vai direto ao IP público já validado, sem proxies do ambiente, e todos os redirecionamentos de POST são recusados, para que cada reserva autorize um único envio.

Registros criados por versões anteriores não têm `sessao_id` nem `hash_genese` no evento inicial e, por isso, não passam na verificação desta versão.

### Proteções adicionais de gastos e do registro

- Se o custo liquidado passar da reserva original ou do teto efetivo, o custo real é registrado, a conta é congelada e a sessão para.
- Quando há testemunha externa, a verificação exige que o registro termine exatamente no último evento confirmado por ela. Se o processo cair entre a gravação do registro e a da testemunha, o registro também falha na verificação.

