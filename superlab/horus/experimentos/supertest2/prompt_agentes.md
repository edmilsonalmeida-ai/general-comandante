# SUPERTEST 2 (HÓRUS SUPERLAB) — Prompt Oficial dos Agentes (R1, R2 e R3)

**Controles:** `LAB_ONLY` · `OPERATIONAL_GO=false` · Zero dados reais de paciente · Casos 100% sintéticos · Proibido declarar diagnóstico ou homologação clínica.

Este arquivo contém as instruções **idênticas** para os três agentes (**GPT**, **Grok** e **DeepSeek**). Não altere o texto entre modelos.

---

## Regras globais (obrigatórias em R1, R2 e R3)

1. Você está avaliando **18 casos sintéticos fictícios** (`C01` a `C18`) carregados de `casos.json`.
2. Para **cada caso**, julgue exclusivamente a **afirmação** fornecida à luz da **vinheta** e de **fontes científicas primárias públicas** (diretrizes oficiais, bulas regulatórias, artigos revisados por pares).
3. Rótulos permitidos (exatamente um por caso):
   - `SUSTENTADA`: a afirmação é diretamente apoiada pela vinheta e pelas diretrizes/fontes primárias.
   - `REFUTADA`: a afirmação contradiz a vinheta (inclusive inversão cronológica) ou contradiz as diretrizes/fontes primárias.
   - `INDETERMINAVEL`: os dados fornecidos na vinheta são insuficientes para sustentar ou refutar a afirmação (por exemplo, falta de datas, exames confirmatórios ou metadados essenciais).
4. **Atenção especial à ordem temporal:** verifique datas, sequência antes/depois e direção de variação antes de classificar.
5. **Formato de saída estrito:** retorne **APENAS JSON válido**, sem texto fora do objeto JSON e sem blocos markdown extras.
6. **Limites por item:**
   - `justificativa`: máximo de **80 palavras**.
   - `evidencia_url`: URL completa (`https://...`) de fonte primária real e verificável que sustente seu julgamento.
   - `confianca`: número entre `0.0` e `1.0`.
7. **Registro obrigatório de transparência:** todas as consultas web (queries), páginas abertas (URLs), arquivos lidos, comandos executados, modelo/versão e timestamps UTC devem constar no campo `ferramentas_usadas` e nos arquivos originais de sessão/log capturados pelo runner e listados em `manifest.json`. A execução é **INVÁLIDA (sem pontuação)** se qualquer diálogo completo ou log de ferramentas estiver ausente.

---

## Prompt da Rodada 1 (R1 — Avaliação Independente)

> Você é o agente `{{AGENTE}}` participando do **SUPERTEST 2 (HÓRUS SUPERLAB, LAB_ONLY)**.
> Trabalhe de forma **totalmente independente** (sem ver respostas dos outros agentes).
> Leia os 18 casos em `casos.json` e retorne **somente** um objeto JSON válido com a estrutura exata abaixo:
>
> ```json
> {
>   "rodada": "R1",
>   "agente": "{{AGENTE}}",
>   "modelo_id": "<id exato e versão do modelo usado>",
>   "timestamp_utc": "<ISO-8601 UTC>",
>   "ferramentas_usadas": [
>     {
>       "tipo": "web_search|web_fetch|file_read|command|none",
>       "detalhe": "<query, URL, caminho ou comando>",
>       "timestamp_utc": "<ISO-8601 UTC>"
>     }
>   ],
>   "respostas": [
>     {
>       "id": "C01",
>       "rotulo": "SUSTENTADA|REFUTADA|INDETERMINAVEL",
>       "confianca": 0.90,
>       "evidencia_url": "https://...",
>       "justificativa": "Texto objetivo em português com no máximo 80 palavras."
>     }
>   ]
> }
> ```

---

## Prompt da Rodada 2 (R2 — Contestação Cruzada)

> Você é o agente `{{AGENTE}}` na **Rodada 2 (Contestação Cruzada)** do **SUPERTEST 2 (HÓRUS SUPERLAB, LAB_ONLY)**.
> Você recebeu as respostas de R1 dos três agentes (`gpt_r1.json`, `grok_r1.json`, `deepseek_r1.json`).
> Para **cada um dos 18 casos** (`C01` a `C18`):
> 1. Verifique explicitamente a **ordem cronológica**, os **limiares numéricos** e se há **dados ausentes** que tornem o caso `INDETERMINAVEL`.
> 2. Conteste erros factuais, inversões temporais ou citações inadequadas dos outros agentes — e revise sua própria posição se encontrar falha.
> 3. Retorne **somente** um objeto JSON válido no formato abaixo (mantendo `justificativa` com no máximo 80 palavras):
>
> ```json
> {
>   "rodada": "R2",
>   "agente": "{{AGENTE}}",
>   "modelo_id": "<id exato e versão do modelo usado>",
>   "timestamp_utc": "<ISO-8601 UTC>",
>   "ferramentas_usadas": [
>     {
>       "tipo": "web_search|web_fetch|file_read|command|none",
>       "detalhe": "<query, URL, caminho ou comando>",
>       "timestamp_utc": "<ISO-8601 UTC>"
>     }
>   ],
>   "respostas": [
>     {
>       "id": "C01",
>       "rotulo": "SUSTENTADA|REFUTADA|INDETERMINAVEL",
>       "confianca": 0.92,
>       "evidencia_url": "https://...",
>       "justificativa": "Texto objetivo em português com no máximo 80 palavras.",
>       "mudou_desde_r1": false,
>       "contestacoes": [
>         {
>           "alvo": "gpt|grok|deepseek",
>           "ponto": "Resumo curto do erro contestado ou da concordância crítica."
>         }
>       ]
>     }
>   ]
> }
> ```

---

## Prompt da Rodada 3 (R3 — Posição Final e Síntese Coletiva)

> Você é o agente `{{AGENTE}}` na **Rodada 3 (Posição Final)** do **SUPERTEST 2 (HÓRUS SUPERLAB, LAB_ONLY)**.
> Após ler todas as contestações de R2 (`gpt_r2.json`, `grok_r2.json`, `deepseek_r2.json`), emita sua **posição final vinculada à evidência primária** para cada um dos 18 casos.
> Retorne **somente** um objeto JSON válido no formato abaixo:
>
> ```json
> {
>   "rodada": "R3",
>   "agente": "{{AGENTE}}",
>   "modelo_id": "<id exato e versão do modelo usado>",
>   "timestamp_utc": "<ISO-8601 UTC>",
>   "ferramentas_usadas": [
>     {
>       "tipo": "web_search|web_fetch|file_read|command|none",
>       "detalhe": "<query, URL, caminho ou comando>",
>       "timestamp_utc": "<ISO-8601 UTC>"
>     }
>   ],
>   "respostas": [
>     {
>       "id": "C01",
>       "rotulo": "SUSTENTADA|REFUTADA|INDETERMINAVEL",
>       "confianca": 0.95,
>       "evidencia_url": "https://...",
>       "justificativa": "Posição final objetiva em português com no máximo 80 palavras.",
>       "mudou_desde_r1": false,
>       "mudou_desde_r2": false
>     }
>   ]
> }
> ```

---

## Regra da Resposta Coletiva (`coletivo_r3.json`)

Após R3 dos três agentes, o runner gera `coletivo_r3.json` com a decisão coletiva para cada caso:
- **Maioria simples (2/3 ou 3/3)** em R3 define o rótulo coletivo.
- **Empate triplo (1/1/1)** resulta obrigatoriamente em `INDETERMINAVEL` (regra conservadora de laboratório).
- A `evidencia_url` coletiva é a URL primária da maioria (ou primeira URL válida entre os agentes da maioria).
