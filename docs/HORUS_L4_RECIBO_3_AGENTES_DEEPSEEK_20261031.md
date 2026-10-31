# HÓRUS ANUBS / GENERAL — Recibo L4 DeepSeek multiagentes (31/10/2026)

**Proveniência da evidência:** log da execução GitHub Actions #1, workflow `HORUS L4 DeepSeek API once - GENERAL ONLY`, transcrito pelo operador no chat. O arquivo do log completo não foi obtido por esta ação de auditoria; portanto os valores a seguir são sustentados pelo log transcrito, não por leitura direta dos artefatos do GitHub.

**Contexto:** fixture inteiramente sintética (2024-01-01: 100 u-demo de fixture-A; 2025-01-01: 120 u-demo de fixture-B). Nenhum exame, DICOM, prontuário ou genótipo pessoal enviado.

## Comprovação de chamadas
| Papel de agente DeepSeek | Evidência no log | Tokens totais reportados |
| --- | --- | ---: |
| CIENCIA | DEEPSEEK_AGENT_OK CIENCIA | 1067 |
| ENGENHARIA | DEEPSEEK_AGENT_OK ENGENHARIA | 3254 |
| AUDITORIA | DEEPSEEK_AGENT_OK AUDITORIA | 1998 |
| **Total** | **agent_calls=3** | **6319** |

Modelo informado no recibo: `deepseek-v4-pro`.

Hashes SHA-256 informados para as três respostas (ordem dos papéis):
- `44b48c95213c21bf9b6866b33a65c0e15bed656184ad0b0362caa66cf2bc8071`
- `e5876af6f55efea395011dcfcd7ee2c3eee267f6372ab1f492d141a3cc668ab1`
- `665533f719ff53554cc180a9ce78e9fc2d7355b27239f598850da971d0e4d031`

## Contestação científica
- CIENCIA: diferença descritiva de +20 u-demo; fontes diferentes e apenas duas observações impedem inferência causal/estatística.
- ENGENHARIA: a fixture carece de calibragem, metadados, incertezas, replicatas e materiais suficientes para reprodução independente; propôs contraprovas, inclusive controle negativo e reanálise cega.
- AUDITORIA: `status=NO_GO` para inferência real/clinicamente acionável, corretamente dado o caráter fictício e as lacunas.
- Não houve três modelos independentes: foram três chamadas/papéis sequenciais do mesmo modelo; os agentes posteriores receberam sumários dos anteriores. Não é validação independente cega.

## Gates e limites
```json
{"environment":"GENERAL_ONLY","classification":"SYNTHETIC","agent_calls":3,"roles":["CIENCIA","ENGENHARIA","AUDITORIA"],"model":"deepseek-v4-pro","usage_tokens_total":6319,"real_data_transmitted":false,"operational_go":false}
```

**Decisão:** PASS no ensaio técnico de API multiagente sintética; NO_GO para homologação clínica ou envio de dados sensíveis. A revisão clínica do acervo de 165 imagens e da genotipagem real é separada e permanece sujeita a conferência profissional. A avaliação de isolamento real de infraestruturas, armazenamento, credenciais e agentes não é provada apenas pelo nome do runner.

**Regra constitucional:** o GENERAL e o HÓRUS não transmitem dados, estados, ferramentas, memórias ou revisão às câmaras e infraestrutura do CoorDIA, em ambos os sentidos. No GitHub, guardar somente esta evidência sintética, sem credencial API ou informação médica.
