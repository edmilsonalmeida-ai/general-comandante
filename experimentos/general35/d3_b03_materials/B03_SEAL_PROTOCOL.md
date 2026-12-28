# B03 — protocolo de pré-selo (sem itens de holdout)

Referência: #35 comentários 8135932681, 8136020365, 8136034447.

**Estado:** protocolo documentado · holdout **NÃO gerado** · **NÃO selado** · **NÃO executado**.

## Braços (mesma informação admissível)

| Código | Descrição |
|--------|-----------|
| M0 | modelo sem memória auxiliar |
| M1 | modelo com memória auxiliar |
| D | motor determinístico **sem** IA |
| H0 | híbrido (modelo escolhe op/operandos + motor) sem memória |
| H1 | híbrido com memória |
| T-neutro | transferência: controle neutro/placebo |

Sessões independentes, ordem aleatória, sem feedback/cache cruzado.
D não recebe fatos pré-extraídos indisponíveis aos outros.

## Gates em cascata

1. **Framing fail-closed** (este pacote): raw/derived hash; ancoragem de período/território = FAIL.  
2. **DEV público inédito** (não holdout): meta sugerida 8 casos / formato 8/8, decisões ≥24/32, numéricos ≥4/8, invariância ≥3/4.  
3. **Regressão DEV** antes do selo.  
4. **Selar holdout** (24 casos / 12 famílias) **antes** de qualquer exposição; critérios originais 22/24, 72/96, 12/24; invariância conjunta proposta ≥9/12 — **ratificar antes do selo**.  
5. Um output por caso; sem best-of/replay.  
6. Dois avaliadores cegos à identidade do modelo.  
7. B02 **nunca** reutilizado para tuning.

## Registro obrigatório no selo (quando houver)

- timestamp UTC, commit SHA, digest do arquivo de itens (privado)
- lista de braços e seeds de ordem
- critérios numéricos congelados
- responsável pelo custody do oracle (fora do GitHub público)

## Proibido neste arquivo / branch

- Gerar ou colar enunciados de holdout  
- Declarar `semantic_learning_proven=true`  
- Gastar provider / alterar MAIN operacional

`LAB_ONLY | OPERATIONAL_GO=false | paid_usd=0`
