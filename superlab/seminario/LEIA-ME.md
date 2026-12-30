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
| `--rodadas <n>` | No debate, número de rodadas definido pelo líder. |
| `--lider <gpt\|grok\|deepseek>` | Líder da sessão. Padrão: o campo `lider` da configuração (`gpt`). |
| `--resumo-a-cada <n>` | A cada N rodadas, o líder escreve um resumo parcial. Os turnos seguintes recebem esse resumo mais as falas recentes, em vez do histórico inteiro. A transcrição integral continua guardada. |
| `--teto-usd <valor>` | Teto base do DeepSeek na sessão. Padrão: 0.05. Não aceita mais que 0.05. |
| `--extra-usd <valor>` | Extra liberado pelo líder no início. Padrão: 0. Máximo: 1.00. |
| `--justificativa-extra "..."` | Obrigatória quando o extra é maior que zero. |
| `--max-ferramentas-por-turno <n>` | Máximo de ferramentas que o DeepSeek pode usar num turno. Padrão: 15. |
| `--config <arquivo>` | Outra configuração. |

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

Liberar o extra no início, pelo líder `grok`:

```powershell
python .\seminario.py --extra-usd 0.20 --lider grok --justificativa-extra "mais rodadas para fechar o plugin"
```

Liberar o extra no meio da sessão: quando o teto for atingido, se a última fala do líder tiver uma linha assim, o extra é aplicado (até US$ 1,00 no total), aparece na tela e fica gravado:

```text
LIBERAR_EXTRA: 0.20 | precisamos de mais testes
```

Como o teto é protegido:

- Antes de cada chamada, o programa reserva o custo do pior caso: os bytes UTF-8 do pedido pelo preço de entrada sem cache, mais `max_tokens` pelo preço de saída. Se o que já foi gasto, mais o reservado, mais esse pior caso passar do teto, a chamada não é enviada.
- Cada ida à API dentro de um turno com ferramentas também passa por essa reserva.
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

A câmara em si fica em `C:\Users\superlab-horus\SUPERLAB-HORUS\camara\<sessao>`, ou na pasta passada em `--camara`.

Antes de exportar, o programa procura o valor da chave e da senha do ZIP nos arquivos. Se encontrar, a exportação é abortada. A chave nunca é gravada, e o cabeçalho de autorização não entra no registro.

## 9. Provar que a chave foi revogada

Depois de revogar a chave no painel do DeepSeek, coloque a chave revogada na variável e rode:

```powershell
python .\seminario.py verify-revoked
```

O programa faz uma única chamada. Se a resposta for **401**, a revogação fica confirmada e gravada. Qualquer outra resposta significa que a revogação não foi confirmada.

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
