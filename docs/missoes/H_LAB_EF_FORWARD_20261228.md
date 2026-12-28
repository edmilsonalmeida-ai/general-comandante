# H-LAB / E / F — encaminhamento operacional · 28/12/2026

SHA base main no momento da redação: `85ec6afe69b0e6061b918dcf012954658a3da84c` (#149 G4 possession preflight integrado).

`LAB_ONLY` · `OPERATIONAL_GO=false` · `WRITE_ESCOLAR=NO_GO` · `paid_usd=0` novos.

Este documento **não** autoriza POST pago, repair ACL, T2 nem L4. Consolida o que já está comprovado e o que falta no host.

---

## 1. Homologação H-LAB (proposta de escopo comprovado)

### Inclui (evidência pública / LAB)

| Área | Evidência |
|------|-----------|
| Executor / GEN2 / diálogo / recuperação | Runs e recibos em #26/#35 (P1) |
| Fila / contratos offline | #134, #145 candidatos; #149 preflight posse |
| ACL fixture descartável | #132 PASS (protegida); #141 RO host **UNPROTECTED** |
| Contabilidade offline | #146 CI 21/21; `MATCHED_CONTENT_ONLY` ≠ `billing_reconciled` |
| RASTRO RO | #144 / runs RO; `host_eligible=false`, `repair_authorized=false` |
| D load 3B + contexto | #35; **não** mérito semântico |
| Framing fail-closed (DEV) | branch `lab/d-materials-b03-g4-e-20261228` · 7/7 unittest |

### Explicitamente **fora** de H-LAB

- SUPERTEST L4 global GPT×DeepSeek (F1)
- `billing_reconciled=true` sem extrato atribuível
- `semantic_learning_proven`
- G4 live dos 7 plugins com recibo autenticado
- `OPERATIONAL_GO=true` / missão #25 automática
- HÓRUS produção / CoorDIA lease distribuído

**Texto de GO sugerido (titular):**  
> Homologo **H-LAB** no SHA `85ec6afe…` em 28/12/2026. F1–F3 operacionais permanecem abertos. `OPERATIONAL_GO=false`.

---

## 2. E-LEGACY-HOLD (formalização)

Estado dos 3 recibos locais (~2139 tokens, estimativa conservadora ~957 µUSD): **não** atribuídos ao painel/fornecedor (export 30d zerado; suporte sem resposta).

| Campo | Valor |
|-------|--------|
| `billing_reconciled` | **false** |
| `source_authenticated` | **false** |
| `live_authorized` | **false** até canário elegível |
| `legacy_held_micro_usd` | 957 (estimativa local, **não** cobrança oficial) |
| `retry_allowed` | **false** no histórico |
| Canário ≤ US$0,01 | Ratificado **condicional** a custódia/elegibilidade; **não** executado |

**Hold significa:** preservar os 3 recibos e a pendência; nenhum novo POST “para limpar”; não declarar quitação; F1 bloqueado até A (extrato) ou canário OK pós-gates.

---

## 3. Custódia host (E técnica)

| Observação | Resultado |
|------------|-----------|
| #141 shape RO | `UNPROTECTED`, `control_fixture_match=false` |
| Repair / fixture #132 no real | **NO-GO** |
| RASTRO combined (#147) | memória/sintetico; `host_eligible=false` |
| Windows | Offline confirmado em revisão #26 |

Próximo no host: Idle + observação só se houver **delta** autorizado; senão manter STOP.

---

## 4. G4 — sete plugins

Manifestos v0.2.0 em `plugins/`. Preflight posse #149 na main = **contrato inativo**, não G4 live.

| Plugin | G4 autenticado |
|--------|----------------|
| ambiente … territorio (7) | **BLOCKED** até GEN2 + lease + 1 consulta + recibo |

Piloto sugerido quando host online: `general-territorio` **ou** `general-bibliometria`.

---

## 5. F — sequência (inalterada)

1. E: extrato **ou** hold + canário elegível  
2. PILOT_READY / attempt 1  
3. F1 oito cenários ≤ residual  
4. F2 auditoria  
5. F3 GO humano  

Sem passo 1 → **F_GLOBAL=NO-GO**.

---

## 6. Ações humanas mínimas (host)

1. Export DeepSeek por chave **ou** resposta suporte (3 IDs).  
2. Ligar runner Idle quando for operar G4/canário.  
3. Opcional: comentar GO H-LAB com o texto da §1.  
4. **Não** pedir “executar tudo” sem (1) ou (2) — o teto remoto já foi atingido.

---

## 7. Referências

- #26 · #35 · PRs #146 #147 #148 #149 #141 #132  
- Materiais framing: `lab/d-materials-b03-g4-e-20261228`  
- Titular: D3 diferido; prioridade plugins + E/F (8147970521)
