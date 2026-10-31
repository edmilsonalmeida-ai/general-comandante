# Pipeline dual — produtor + DeepSeek revisor

Default **OFF**. Só `document_production` (parecer/relatório).

## Flags
- `GENERAL_MODEL_ENABLED` ou `SUPERLAB_DUAL_MODEL_ENABLED`
- `DEEPSEEK_API_KEY` (ambiente; nunca Git)
- `SUPERLAB_MODEL_MAX_CALLS` (default 3)
- Ômega: `OMEGA_MODEL_PRODUCTION_ENABLED`

## Papéis
- Produtor: stub ou GPT (a ligar)
- Revisor: DeepSeek → ACCEPT | REVISE | REFUSE
- ACCEPT ≠ L4 ≠ aprovação acadêmica

```bash
cd academic_lab && python -m unittest test_dual_pipeline -v
```
