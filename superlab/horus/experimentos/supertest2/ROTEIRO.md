# SUPERTEST 2 (HÓRUS SUPERLAB) — Roteiro de Execução no PC do Titular

**Controles:** `LAB_ONLY` · `OPERATIONAL_GO=false` · Zero dados reais de paciente · **Nunca commitar saídas da execução no GitHub.**

---

## 1. Onde colocar os arquivos (fora de qualquer repositório Git)

Execute no Windows sob a pasta isolada do usuário `superlab-horus` (fora de qualquer `git checkout`):

```powershell
$WORK = "C:\Users\superlab-horus\SUPERLAB-HORUS\supertest2_exec"
New-Item -ItemType Directory -Force -Path "$WORK\kit", "$WORK\outputs\prompts", "$WORK\outputs\respostas", "$WORK\outputs\sessoes\codex", "$WORK\outputs\sessoes\grok", "$WORK\outputs\sessoes\deepseek", "$WORK\outputs\logs_ferramentas" | Out-Null
Set-Location $WORK
```

---

## 2. Baixar o kit da branch (URLs raw fixadas no commit SHA) e conferir SHA-256

O kit público (sem gabarito) está na branch `lab/superlab-horus-supertest2-20261230` do repositório `edmilsonalmeida-ai/general-comandante`, na pasta `superlab/horus/experimentos/supertest2/`.

Substitua `<COMMIT_SHA>` pelo SHA exato informado no relatório de entrega (nunca baixe sem conferir os hashes contra `manifest_kit.json`):

```powershell
$SHA = "<COMMIT_SHA>"
$BASE_RAW = "https://raw.githubusercontent.com/edmilsonalmeida-ai/general-comandante/$SHA/superlab/horus/experimentos/supertest2"

$arquivos = @("casos.json", "casos.md", "prompt_agentes.md", "pontuar.py", "ROTEIRO.md", "manifest_kit.json")
foreach ($f in $arquivos) {
    Invoke-WebRequest -Uri "$BASE_RAW/$f" -OutFile "$WORK\kit\$f"
}

# Conferir SHA-256 de todos os arquivos baixados contra manifest_kit.json
$manifestKit = Get-Content "$WORK\kit\manifest_kit.json" -Raw | ConvertFrom-Json
foreach ($entry in $manifestKit.arquivos.PSObject.Properties) {
    $calc = (Get-FileHash "$WORK\kit\$($entry.Name)" -Algorithm SHA256).Hash.ToLower()
    if ($calc -ne $entry.Value.ToLower()) {
        throw "HASH DIVERGENTE em $($entry.Name): esperado $($entry.Value), obtido $calc"
    }
    Write-Host "OK $($entry.Name): $calc"
}
```

> **Sigilo do gabarito:** `private/gabarito.json` **não** está no GitHub. Ele permanece lacrado com o auditor independente (Grok Bot), e apenas seu SHA-256 está registrado em `manifest_kit.json` e na proposta. Após o teste, a pasta temporária do kit na branch será removida.

---

## 3. Portões do Titular antes de iniciar

1. **GPT (Codex CLI):** autenticado pela cota ChatGPT Plus; opção *"Melhorar o modelo para todos"* desligada.
2. **Grok (Grok CLI headless):** autenticado pela cota X Premium; uso de conversas para treinamento desligado.
3. **DeepSeek (API paga — PORTÃO DO TITULAR):** gerar **nova chave exclusiva** com **teto rígido de US$ 0,05**, exportar apenas na variável de ambiente da sessão atual e **revogar imediatamente após R3**:
   ```powershell
   $env:DEEPSEEK_API_KEY = "<CHAVE_EXCLUSIVA_TETO_0_05>"
   ```
   **Nunca** grave a chave em arquivo, log, JSON, histórico ou repositório.

---

## 4. Captura obrigatória de diálogos, sessões e uso de ferramentas

A execução será declarada **INVÁLIDA (SEM PONTUAÇÃO)** pelo auditor e por `pontuar.py` se faltar qualquer item abaixo:

1. **Prompts completos enviados e respostas completas recebidas** de cada modelo em cada rodada (R1, R2, R3), com SHA-256;
2. **Arquivos originais de sessão:**
   - Codex rollouts de `~/.codex/sessions` (Windows: `$env:USERPROFILE\.codex\sessions`);
   - Sessões do Grok de `~/.grok/sessions` (Windows: `$env:USERPROFILE\.grok\sessions`);
   - Requisições e respostas brutas JSON do DeepSeek (**sem cabeçalho Authorization e sem a chave**);
3. **Todo uso de ferramentas por agente:** buscas web (queries), páginas abertas (URLs), arquivos lidos e comandos executados, com timestamps UTC;
4. **IDs e versões exatas dos modelos** utilizados em cada rodada;
5. **`manifest.json`** listando cada artefato da pasta `outputs/` com seu SHA-256.

---

## 5. Comandos concretos de captura por agente e rodada (R1, R2, R3)

Repita a estrutura para `r1`, `r2` e `r3`. Antes de chamar cada modelo, salve o prompt exato montado em `$WORK\outputs\prompts\<agente>_<rodada>_prompt.txt`.

### 5.1 GPT via Codex CLI (`codex exec --json` salvo em arquivo)

```powershell
$RODADA = "r1" # repita para r2 e r3
$PROMPT_FILE = "$WORK\outputs\prompts\gpt_${RODADA}_prompt.txt"
Get-Content $PROMPT_FILE -Raw | codex exec --json -o "$WORK\outputs\respostas\gpt_${RODADA}.json" - `
  1> "$WORK\outputs\logs_ferramentas\gpt_${RODADA}_codex_events.jsonl" `
  2> "$WORK\outputs\logs_ferramentas\gpt_${RODADA}_stderr.log"

# Copiar rollouts originais do Codex (~/.codex/sessions)
Copy-Item -Recurse -Force "$env:USERPROFILE\.codex\sessions\*" "$WORK\outputs\sessoes\codex\"
```

### 5.2 Grok via Grok CLI (headless com saída JSON/stream salva em arquivo)

```powershell
$RODADA = "r1" # repita para r2 e r3
$PROMPT_FILE = "$WORK\outputs\prompts\grok_${RODADA}_prompt.txt"
$PROMPT_TXT = Get-Content $PROMPT_FILE -Raw
grok --headless --output-format stream-json -p $PROMPT_TXT `
  1> "$WORK\outputs\logs_ferramentas\grok_${RODADA}_stream.jsonl" `
  2> "$WORK\outputs\logs_ferramentas\grok_${RODADA}_stderr.log"

# Salvar o JSON estruturado final do agente em $WORK\outputs\respostas\grok_${RODADA}.json
# Copiar sessões originais do Grok (~/.grok/sessions)
Copy-Item -Recurse -Force "$env:USERPROFILE\.grok\sessions\*" "$WORK\outputs\sessoes\grok\"
```

### 5.3 DeepSeek via API (`curl.exe -o`, chave apenas em variável de ambiente)

```powershell
$RODADA = "r1" # repita para r2 e r3
$promptText = Get-Content "$WORK\outputs\prompts\deepseek_${RODADA}_prompt.txt" -Raw
$payload = @{
    model = "deepseek-chat"
    temperature = 0
    response_format = @{ type = "json_object" }
    messages = @(
        @{ role = "system"; content = "Responda estritamente em JSON válido conforme o esquema solicitado." }
        @{ role = "user"; content = $promptText }
    )
} | ConvertTo-Json -Depth 6

$reqPath = "$WORK\outputs\sessoes\deepseek\deepseek_${RODADA}_request.json"
$rawPath = "$WORK\outputs\sessoes\deepseek\deepseek_${RODADA}_response_raw.json"
[System.IO.File]::WriteAllText($reqPath, $payload, [System.Text.UTF8Encoding]::new($false))

curl.exe -sS -X POST "https://api.deepseek.com/chat/completions" `
  -H "Content-Type: application/json" `
  -H "Authorization: Bearer $env:DEEPSEEK_API_KEY" `
  --data-binary "@$reqPath" `
  -o "$rawPath"

$raw = Get-Content $rawPath -Raw | ConvertFrom-Json
[System.IO.File]::WriteAllText("$WORK\outputs\respostas\deepseek_${RODADA}.json", $raw.choices[0].message.content, [System.Text.UTF8Encoding]::new($false))
```

> **Após R3:** revogue a chave da API do DeepSeek no painel, salve o recibo/extrato de custo (sem a chave) em `$WORK\outputs\deepseek_recibo_custo.json` e execute `Remove-Item Env:DEEPSEEK_API_KEY`.

---

## 6. Consolidar `coletivo_r3.json` e gerar `manifest.json`

1. Gere `$WORK\outputs\respostas\coletivo_r3.json` aplicando maioria simples em R3 (empate 1/1/1 = `INDETERMINAVEL`).
2. Gere `$WORK\outputs\manifest.json` com o SHA-256 de **cada arquivo** em `outputs/`:

```powershell
$files = Get-ChildItem -Path "$WORK\outputs" -Recurse -File | Where-Object { $_.Name -ne "manifest.json" }
$artefatos = @()
foreach ($f in $files) {
    $rel = $f.FullName.Substring("$WORK\outputs\".Length).Replace("\", "/")
    $h = (Get-FileHash $f.FullName -Algorithm SHA256).Hash.ToLower()
    $artefatos += @{ caminho = $rel; sha256 = $h; bytes = $f.Length }
}
$manifest = @{
    versao = "SUPERTEST-2-2026-12-30"
    gerado_em_utc = (Get-Date).ToUniversalTime().ToString("o")
    casos_sha256 = (Get-FileHash "$WORK\kit\casos.json" -Algorithm SHA256).Hash.ToLower()
    modelos = @{
        gpt = "<MODEL_ID_E_VERSAO_CODEX>"
        grok = "<MODEL_ID_E_VERSAO_GROK>"
        deepseek = "<MODEL_ID_E_VERSAO_DEEPSEEK>"
    }
    artefatos = $artefatos
} | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText("$WORK\outputs\manifest.json", $manifest, [System.Text.UTF8Encoding]::new($false))
```

---

## 7. Entrega ao Auditor Independente (ZIP criptografado AES-256)

1. **Nunca** commite `outputs/` nem o ZIP no GitHub.
2. Compacte `$WORK\outputs` em um ZIP criptografado com **AES-256** (senha digitada interativamente, nunca gravada em comando nem enviada no chat):
   ```powershell
   & "C:\Program Files\7-Zip\7z.exe" a -tzip -mem=AES256 -p "$WORK\SUPERTEST2_HORUS_OUTPUTS_20261230.zip" "$WORK\outputs\*"
   ```
3. Envie o ZIP para a pasta do Google Drive do titular **`SECRETARIA/HORUS`** (sem compartilhamento).
4. **Nunca escreva a senha no chat** nem no Drive; guarde-a apenas no gerenciador de senhas do titular.
5. Após o encerramento da auditoria, exclua `$WORK` do PC local e solicite a remoção da pasta temporária do kit na branch.
