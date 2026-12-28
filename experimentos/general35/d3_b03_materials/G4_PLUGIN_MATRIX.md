# G4 — matriz dos sete plugins (28/12)

Fonte de manifesto: `plugins/*/plugin.json` v0.2.0 em `main` @ a2c93ae.  
README: CLI pessoal `python -m general_executor.fontes44` **não** é agente autenticado.

## Critério G4 (mínimo)

1. Identidade GEN2 assinada  
2. Lease/claim durável  
3. Uma consulta **sintética** no escopo do plugin  
4. Recibo com digest + proveniência  
5. Sem copiar saída de outro integrante  

Sem (1)–(4) → **BLOCKED** (texto G3/G4 da issue #35: não simular independência).

## Matriz

| # | Plugin | Escopo | Runtime local | Sessão assinada | Recibo G4 | Estado |
|---|--------|--------|---------------|-----------------|-----------|--------|
| 1 | `general-ambiente` | MapBiomas / INPE catálogo local | MCP stdio | não nesta rodada | — | **BLOCKED** |
| 2 | `general-bibliometria` | DOI / Crossref / OpenAlex local | MCP stdio | não | — | **BLOCKED** |
| 3 | `general-ciencia` | CAPES / SciELO JSON local | MCP stdio | não | — | **BLOCKED** |
| 4 | `general-deepseek` | piloto sintético 14 itens **sem envio** | MCP stdio | não | — | **BLOCKED** |
| 5 | `general-educacao` | INEP / FNDE HTML local | MCP stdio | não | — | **BLOCKED** |
| 6 | `general-juridico` | IOMAT; DataJud desabilitado | MCP stdio | não | — | **BLOCKED** |
| 7 | `general-territorio` | IBGE/SIDRA; rede off até permissão host | MCP stdio | não | — | **BLOCKED** |

## Piloto único (quando canal existir)

Ordem sugerida: **territorio** (já houve provas públicas IBGE/SIDRA em outras frentes) **ou** **bibliometria** (DOI sintético sem cota).  
Um plugin por vez; publicar só recibo sanitizado (digest, timestamps, `ok`, sem PII).

## Não confundir

| Artefato | Substitui G4? |
|----------|---------------|
| #134 contrato offline de fila | **Não** |
| unittest / MCP local sem identidade | **Não** |
| RESULTADO-L4-FONTES44.json histórico | Evidência antiga; revalidar sob G4 |

`OPERATIONAL_GO=false | paid_usd=0`
