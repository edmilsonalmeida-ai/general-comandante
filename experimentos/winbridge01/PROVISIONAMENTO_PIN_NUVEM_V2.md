# Provisionamento Independente do Pin da Nuvem e Custódia de Runtime (V2 — LAB_ONLY)

**Escopo:** `LAB_ONLY` | `OPERATIONAL_GO=false` | `WRITE_ESCOLAR=NO_GO`  
**Estado atual de autenticação de host:** `host_authenticated=false` (mantido explicitamente até a execução do teste real único Windows↔nuvem com chaves provisionadas fora de banda).

---

## 1. Por que as chaves efêmeras de #98 não provam identidade

No script `scripts/general26_handoff_lab.py` (#98), o produtor e o recuperador geram chaves Ed25519 efêmeras em tempo de execução e gravam o rótulo de boot/nome de máquina no artefato. Esse desenho é útil para validar o formato de checkpoint/ACK em fixture, mas **não prova identidade de host**:

- Um rótulo de boot ou `COMPUTERNAME` pode ser autodeclarado.
- Confiança em chave autodeclarada (TOFU / *Trust On First Use*) não estabelece vínculo entre o executor em nuvem e o produtor Windows.
- Por isso, `host_authenticated` permanece `false` em todas as provas de fixture descartável.

---

## 2. Modelo de provisionamento independente (sem TOFU)

A autoridade V2 (`general_lab_queue.executor_pin_v2`) exige **dois pares Ed25519 independentes**, gerados em fronteiras de custódia separadas e pinados pelo dono confiável (`general_lab_owner`) antes de qualquer execução:

| Papel | `host` (exemplo LAB) | `worker` (exemplo LAB) | Onde a chave privada nasce e fica | Quem conhece a chave pública |
|---|---|---|---|---|
| **Produtor Windows** | `win-desktop-17h2jdj` | `lab-win-producer` | Gerada localmente no Windows sob custódia do titular (pasta do usuário / DPAPI; **sem** alterar ACLs de `C:\` nem `C:\actions-runner-general`) | Titular extrai apenas os 32 bytes públicos + SHA-256 |
| **Recuperador Nuvem** | `cloud-gh-runner` | `lab-cloud-recovery` | Gerada fora de banda pelo titular em ambiente isolado (**nunca** gerada pelo runner nem compartilhada com o Windows) e depositada como secret exclusivo do environment `lab` (com aprovação manual obrigatória de `edmilsonalmeida-ai`) | Titular extrai apenas os 32 bytes públicos + SHA-256 |

### Invariantes obrigatórios do pin

1. **Chaves distintas:** `producer_public != recovery_public`, ambas com exatamente 32 bytes e diferentes de `0x00 * 32`. O esquema SQL reforça `UNIQUE(public_key)` em `executor_pin_v2` e `CHECK (producer_key_sha256 <> recovery_key_sha256)` em `handoff_evidence_v2`.
2. **Escopo exato da fila:** ambos os pins são gravados com o mesmo `(epoch, seal, queue_instance, generation)` da instância da fila no Neon LAB (`lucky-night-40104609`, branch `lab`, DB `general_lab`).
3. **Runtime sem poder de matrícula:** nenhum papel de runtime pode inserir, atualizar ou substituir linhas em `executor_pin_v2`. Apenas `general_lab_owner` grava ou revoga pins.
4. **Revogação e rotação:** para revogar um pin, `general_lab_owner` marca `active = false`, incrementa `generation` e rotaciona `epoch`/`seal`. Novo pin exige novo par gerado fora de banda.

### Procedimento de pinagem (somente após autorização do titular)

1. O titular gera o par Ed25519 do produtor no Windows e anota apenas a chave pública (hex de 64 chars / 32 bytes) e o fingerprint SHA-256.
2. O titular gera o par Ed25519 do recuperador em ambiente isolado, grava a chave privada somente no secret do environment `lab` (nunca em git, issues, PRs ou chat) e anota a chave pública e o fingerprint SHA-256.
3. O titular confirma `producer_public != recovery_public`.
4. Usando a conexão confiável de `general_lab_owner` em `general_lab`, o titular insere as duas linhas em `general_lab_queue.executor_pin_v2` com `active = TRUE`, dentro do mesmo `(epoch, seal, queue_instance, generation)`.

---

## 3. Papel de runtime e grant mínimo no Neon LAB

O candidato está isolado em `experimentos/winbridge01/grant_v2_runtime_candidate.sql` (ainda **não aplicado** em nenhum banco real):

- **Separação estrita de papéis:**
  - `general_lab_owner`: dono exclusivo do schema `general_lab_queue`, executa o DDL e as transações atômicas de `LeaseAuthority` (`reserve_and_mark`, `complete`, `complete_handoff`). Nenhum outro papel pode ser membro de `general_lab_owner` (`_owner_only` bloqueia).
  - `general_lab_v2_reader`: papel `LOGIN` dedicado, criado do zero — **sem** `SUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOINHERIT`, `NOREPLICATION`, `NOBYPASSRLS`, **nunca reutilizando papéis ou credenciais `NOLOGIN`** (ratificação #26 comentário `8175320725`).
- **Privilégios mínimos de `general_lab_v2_reader`:**
  - `CONNECT` em `general_lab` e `USAGE` (sem `CREATE`) em `general_lab_queue`.
  - `SELECT` apenas nas 4 tabelas V2 (`executor_pin_v2`, `lease_v2`, `receipt_v2`, `handoff_evidence_v2`).
  - `SELECT` em 8 colunas mínimas de `general_lab_queue.job` (`id, request_digest, operation, state, worker, fence, receipt_digest, lease_until`).
  - Nenhum `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`, `CREATE` ou `EXECUTE` em funções da fila.
  - `default_transaction_read_only = on`, `search_path = pg_catalog, pg_temp`, `statement_timeout = '5s'`, `lock_timeout = '3s'`.
- **Custódia da senha:** definida fora de banda pelo titular no Neon Console / `psql`; nenhuma senha ou connection string entra no repositório ou na saída de testes.

---

## 4. Critério para sair de `host_authenticated=false`

`host_authenticated` só pode passar para `true` após **todos** os passos abaixo, nessa ordem:

1. Nova revisão independente desta branch (`lab/p2-v2-correcoes-20261229`) com veredito GO.
2. Autorização explícita do titular para aplicar `receipt_v2_candidate.sql` e `grant_v2_runtime_candidate.sql` no Neon LAB (`lucky-night-40104609`, branch `lab`, DB `general_lab`).
3. Provisionamento independente dos dois pins (`win-desktop-17h2jdj` e `cloud-gh-runner`) em `executor_pin_v2`.
4. Execução única real Windows↔nuvem: interrupção pré-efeito no Windows, expiração real de lease, retomada única na nuvem com `complete_handoff` atômico (`receipt_v2` + `handoff_evidence_v2` + `queue.complete`) e confirmação independente via `general_lab_v2_reader` (`READ ONLY`).
