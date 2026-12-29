# Roteiro Único do Titular — Gates P2 (Windows↔Nuvem V2) e P3 (Revisão Cruzada Autenticada)

**Data:** 29/12/2026 (UTC-4, America/Cuiaba)  
**Escopo:** `LAB_ONLY` | `OPERATIONAL_GO=false` | `WRITE_ESCOLAR=NO_GO` | **Custo: US$ 0**  
**Banco LAB:** Neon projeto `lucky-night-40104609` | branch `lab` | DB `general_lab` (nunca tocar no `wandering-dream-30529528` nem no `coordia-comandante`).  
**Regras invioláveis:** nunca colar senhas, chaves privadas ou connection strings no GitHub ou no chat; nunca desativar o Windows Smart App Control; nunca alterar ACLs de `C:\` ou `C:\actions-runner-general`; aprovação do environment `lab` é sempre manual do titular.

---

## Gate 1 — Integrar as correções V2 revisadas na `main`

A cadeia `#134 -> #145 -> #169` (já com as correções de `#173`, 26 arquivos novos, 0 conflitos com a `main`, CI verde) foi consolidada nesta branch `lab/p2p3-gates-titular-20261229`.

1. Abra o link de comparação `main...lab/p2p3-gates-titular-20261229`, clique em **Create pull request**, depois **Ready for review** (se abrir como rascunho) e **Merge**.
2. Após o merge, feche como superados (sem merge): **#134**, **#145** e **#169**.  
   *(Observação: o **#171** já foi integrado na `main` no commit `16e2d66`, então não precisa ser fechado.)*
3. Atualize o repositório local no Windows (`git pull origin main`).

---

## Gate 2 — Configurar a credencial de leitura pelo canal protegido

O papel `general_lab_v2_reader` já existe no Neon LAB (LOGIN, somente leitura, sem senha).

1. No **Neon Console** (`lucky-night-40104609` → branch `lab` → DB `general_lab`), conectado como `general_lab_owner`, defina uma senha forte exclusiva para o leitor:
   ```sql
   ALTER ROLE general_lab_v2_reader WITH PASSWORD 'COLE_UMA_SENHA_FORTE_AQUI';
   ```
2. No **GitHub** (`Settings → Environments → lab → Environment secrets`), crie ou confirme os secrets abaixo (nunca em arquivo do repositório nem no chat):
   - `GENERAL_LAB_V2_READER_PASSWORD` → a senha que você acabou de definir para `general_lab_v2_reader`.
   - `GENERAL_LAB_OWNER_PASSWORD` → senha do papel `general_lab_owner` no Neon LAB (usada apenas na transação atômica do `LeaseAuthority` no job protegido).
   - Confirme que `GENERAL_LAB_PGHOST` já existe no environment `lab`.

---

## Gate 3 — Gerar e vincular as duas identidades Ed25519 (fronteiras separadas)

Todas as chaves privadas ficam fora do Git. O produtor fica no seu perfil Windows (`%LOCALAPPDATA%\GENERAL\p2-v2-producer\`, sem mexer em ACLs de `C:\` nem `C:\actions-runner-general`); o recuperador vai exclusivamente para o secret do environment `lab`.

No **PowerShell** do Windows (na pasta do repositório `general-comandante`):

1. **Gerar o par do Produtor Windows** (a chave privada fica apenas no Windows):
   ```powershell
   $py = "$env:LOCALAPPDATA\GENERAL\operador-venv\Scripts\python.exe"
   if (-not (Test-Path $py)) { $py = "python" }
   & $py experimentos/winbridge01/provision_keys_v2.py producer-init
   ```
   Anote o valor de `public_key_hex` impresso (64 caracteres hex; a chave privada não é impressa).

2. **Gerar o par do Recuperador Nuvem** em arquivo temporário e cadastrar no GitHub Environment `lab`:
   ```powershell
   $tmpRec = Join-Path $env:TEMP "recovery-v2-temp.ed25519.key"
   & $py experimentos/winbridge01/provision_keys_v2.py recovery-init --key-file $tmpRec
   ```
   - Anote o `public_key_hex` do recuperador.
   - Copie o conteúdo de `$tmpRec` (uma linha base64) **direto** para o secret `GENERAL_LAB_P2_RECOVERY_PRIVKEY_B64` em `Settings → Environments → lab`:
     ```powershell
     Get-Content $tmpRec | Set-Clipboard
     ```
   - **Apague o arquivo temporário imediatamente** após salvar o secret no GitHub:
     ```powershell
     Remove-Item -Force $tmpRec
     ```

3. **Gerar o SQL de pinagem (somente chaves PÚBLICAS)**:
   ```powershell
   & $py experimentos/winbridge01/provision_keys_v2.py pin-sql `
     --producer-pub "<PRODUCER_PUBLIC_KEY_HEX>" `
     --recovery-pub "<RECOVERY_PUBLIC_KEY_HEX>" `
     --epoch "lab-p2-20261229"
   ```
4. Cole o bloco `BEGIN; ... COMMIT;` no **Neon Console** (`general_lab`, como `general_lab_owner`) e execute. Confirme na consulta `SELECT` final que aparecem exatamente 2 linhas ativas (`lab-win-producer` e `lab-cloud-recovery`) com chaves distintas.
5. Guarde o bloco `PARAMETROS PARA O WORKFLOW` (`epoch`, `seal`, `queue_instance`, `generation`, `producer_public_hex`) para o Gate 4.

---

## Gate 4 — Executar a recuperação real Windows↔nuvem (custo US$ 0)

1. No GitHub, abra **Actions → `GENERAL LAB P2 handoff real V2 Windows-nuvem`** (`.github/workflows/general26-p2-handoff-real-v2-lab.yml`).
2. Clique em **Run workflow** (branch `main`) e preencha os 5 campos copiados do passo 3.5:
   - `epoch`
   - `seal`
   - `queue_instance`
   - `generation` (`1`)
   - `producer_public_hex`
3. Clique em **Review deployments**, marque `lab` e clique em **Approve and deploy** (o job `produce_windows` roda no runner Windows self-hosted, interrompe o produtor após assinar o checkpoint com a chave pinada, e o job `recover_cloud_v2` assume no `ubuntu-24.04`, faz o commit atômico V2, executa o readback `READ ONLY` como `general_lab_v2_reader` e publica o recibo validado `general.recibo.v1`).

---

## Gate 5 — Concluir a revisão cruzada autenticada de `vigia` e `conselho` (já pronta na `main`)

**Viabilidade:** **SIM — já está pronta na `main` sem ampliar privilégios e sem novas chaves.**  
O PR #171 (integrado na `main` em `16e2d66`) promoveu o workflow **`GENERAL P3 authenticated two-reviewer LAB`** (`.github/workflows/general35-p3-review-lab.yml`), que reaproveita integralmente o canal de ator GEN2 já autenticado no runner Windows (`GENERAL_LAB_PGHOST` e `GENERAL_LAB_HOST_PASSWORD`, `environment: lab`). Ele executa `vigia` e `conselho` em sequência sobre os 16 recibos sanitizados de G4 (gerando 6 novos recibos autenticados no broker, 3 por revisor, com custo US$ 0).

1. No GitHub, abra **Actions → `GENERAL P3 authenticated two-reviewer LAB`** (`.github/workflows/general35-p3-review-lab.yml`).
2. Clique em **Run workflow** (branch `main`) com os parâmetros exatos pinados na `main`:
   - `reviewed_workflow_id`: `472828102`
   - `reviewed_source_sha256`: `42abf6846ff2eec35ac75fe88e6d31f8ed56af9866071744861f7deb7133e0c8`
3. Quando pedir aprovação do environment `lab`, clique em **Review deployments → lab → Approve and deploy**.

*(Limite honesto já registrado no workflow: o escopo da revisão autenticada atual é `sanitized_receipt_metadata_integrity_only` com `raw_receipt_signatures_independently_checked: false`, porque o broker atual mantém o isolamento em que cada papel só lê seus próprios recibos brutos.)*
