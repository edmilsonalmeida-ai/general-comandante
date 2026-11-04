# HÓRUS ANUBS — SUPERLAB L4
**Sistema de orquestração multiagente para pesquisa científica controlada**  
Branch: `lab/horus-caninos-supertest-l4-20261102` | Isolamento: GENERAL/HÓRUS × CoorDIA absoluto | Sem dados pessoais/clínicos.

## Objetivo
Investigar de forma epistemologicamente rigorosa hipóteses sobre a redução dos caninos hominíneos e possíveis sobreposições de mecanismos com adaptação SIV/HIV, sem extrapolação clínica, sem merge em produção e com rastreabilidade completa.

## Componentes principais
- `supertest_l4.py` + testes: integridade epistemológica (20 testes).
- `deepseek_dual_lab.py` + testes: isolamento de papéis A/B/C, custo e privacidade.
- `superlab_interactive_l4.py` + testes: orquestração interativa A1→B1→A2→B2→C3 (opcional).
- `primary_evidence_gate.py` + testes: gate de fontes primárias (métodos + resultados).
- `hypothesis_crossspecies_g7.py` + testes: hipóteses comparativas G7.
- **Módulos (2026-11-03)**: `superlab_privacy.py`, `superlab_receipt.py`, `superlab_cache.py` (funcional), `test_superlab_robustness.py`, `test_superlab_cache.py`.
- Plano de trabalho: `PLANO_TRABALHO_SUPERLAB_20261103.md`.
- Workflows: offline no runner `GENERAL-LAB-WINDOWS` + despacho pago controlado.

## Orquestração (superlab_interactive_l4.py)
1. **A1**: missão cega (evolução canina, herança, persistência). Sem baseline GPT.
2. **B1**: recebe baseline GPT estático (hasheado), questiona literatura.
3. **A2**: recebe B1 e responde objeções (foco dentário).
4. **B2**: recebe A2 + baseline, confronta.
5. **C3** (opcional): revisor adversarial recebe A2 + B2 + baseline.

Baseline GPT é síntese documental da sessão (não chamada API viva). DeepSeek usa o mesmo modelo com papéis distintos.

## Controles fail-closed
- Autorização: `HORUS_RESEARCH_AUTHORIZATION=AUTORIZO_SOMENTE_PESQUISA_PUBLICA_20261102`
- Revalidação de preço: `DEEPSEEK_PRICE_REVALIDATED=YYYY-MM-DD`
- Reserva de orçamento *antes* da chamada (pior caso).
- Bloqueio de padrões sensíveis via `superlab_privacy.py` (integrado nos scripts principais).
- Validação de schema JSON (status ACCEPT/REVISE/REFUSE + listas obrigatórias + paper_disputes).
- Gate primário: sem métodos+resultados → status `PENDENTE_VERIFICACAO_PRIMARIA`.
- Cache local opcional de JATS via `superlab_cache.py` (`.cache/` gitignored).
- Sempre `scientific_homologation=false` e `USO_CLINICO=NO_GO`.

## Como executar
### Dry-run (seguro, sem custo)
```bash
python pesquisa/horus_caninos_20261102/superlab_interactive_l4.py
python pesquisa/horus_caninos_20261102/deepseek_dual_lab.py --third
python pesquisa/horus_caninos_20261102/primary_evidence_gate.py
```

### Testes offline
```bash
python -m unittest pesquisa/horus_caninos_20261102/test_*.py
```

### Recibo unificado
```python
from superlab_receipt import make_receipt, save_receipt
r = make_receipt(run_type="OFFLINE_TESTS", branch="lab/...", sha="...", tests_passed=76)
save_receipt(r)
```

### Execução paga (somente com autorização explícita + runner Windows)
Requer secrets, data de revalidação e flag no workflow. Preferir workflow_dispatch controlado. Nunca em loop.

## Status científico (resumo G7 / L4)
- Redução de dimorfismo canino em Ardipithecus (~4,4 Ma): fato fóssil.
- Vias de odontogênese (WNT, BMP, FGF etc.): causalidade experimental em modelos.
- Adaptação SIV/HIV e variantes CD4: documentadas, cronologia distinta.
- **Identidade molecular causal caninos ↔ salto SIV/HIV**: NÃO DEMONSTRADA.
- **Homologação científica**: false. Uso clínico: NO-GO.

## Melhorias implementadas (2026-11-03)
- `superlab_privacy.py`: módulo extraído e **integrado** em `superlab_interactive_l4.py` e `deepseek_dual_lab.py`.
- `superlab_receipt.py`: gerador de recibo JSON unificado com hash.
- `test_superlab_robustness.py`: testes de privacidade, limites, schema e DOI inventado.
- `superlab_cache.py`: **funcional** (store/load) + teste de round-trip.
- Plano de trabalho formal criado e atualizado.
- Documentação operacional consolidada neste arquivo.

## Próximas melhorias (ainda abertas)
1. Observabilidade explícita de event type (push vs pull_request) nos workflows.
2. Integração opcional do recibo unificado nos workflows ou dry-runs.
3. Integração fina do cache no `primary_evidence_gate.py` (flag controlada).

## Regras inegociáveis
- Nunca misturar com CoorDIA.
- Nunca enviar dados pessoais, genômicos ou clínicos.
- Nunca alegar homologação científica ou uso clínico a partir deste sistema.
- Preferir continuar/atualizar em vez de duplicar.
- Registrar lacunas como lacunas, não como falhas de software.

## Referências internas
- `ARQUITETURA_SUPERLAB_INTERATIVO_20261102.md`
- `PARECER_FINAL_INTEGRADO_SUPERLAB_L4_20261102.md`
- `PARECER_FINAL_G7_EXECUCAO_DEEPSEEK_REAL_20261102.md`
- `DOSSIE_CIENCIAS_L4.md`
- `PLANO_TRABALHO_SUPERLAB_20261103.md`
- Workflows em `.github/workflows/horus-*.yml`

---
*Documento de consolidação operacional. Atualizado em 2026-11-03 com cache funcional e plano de trabalho.*
