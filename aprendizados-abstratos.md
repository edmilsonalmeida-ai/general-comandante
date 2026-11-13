# Aprendizados Abstratos — Compartilháveis entre GENERAL e CoordIA

Este arquivo registra práticas e padrões que podem ser transferidos entre os dois sistemas **sem qualquer dado**.

**Regra de ouro:** Só entra aqui o que for abstraído. Nenhum dado pessoal ou institucional.

## Padrões validados

1. **Protocolo Antirrepetição 5.0** — Separar CONFIGURADO de VALIDADO; não repetir teste falho sem nova evidência.
2. **Autonomia Proporcional (Colônia 5.0)** — Verde/Amarelo autônomo; Vermelho exige humano.
3. **Estrutura de estado dinâmico** — OBJETIVO / FATOS / HIPÓTESES / PENDÊNCIAS / PRÓXIMA AÇÃO.
4. **Índice vivo de experimentos e auditorias** — Evita perda de conhecimento.
5. **Template de experimento** — Hipótese → Teste mínimo → Evidência → Decisão.
6. **Vigia Estrutural read-only** — Observabilidade sem risco de escrita.
7. **Protocolo de Promoção com Gates** — Evidência + Isolamento + Reversibilidade + Auditoria + Índice + Aprovação humana (quando vermelho).
8. **Painel consolidado de saúde** — Visibilidade única do estado do laboratório.
9. **CI de saúde do lab** — Workflow dedicado que valida estrutura e roda o Vigia.
10. **Gates de readiness e canary offline desde o início** — Reduz risco de promoção acidental e facilita auditoria.
11. **Contratos + trace_id + responsável único por observação** — Permitem falhar e recuperar sem misturar papéis entre componentes.

## Lições recentes do SUPERLAB (abstratas)

- Formalizar o laboratório com constituição reduz atrito e perda de contexto.
- Template + índice vivo transforma experimentos soltos em conhecimento acumulado.
- Gates explícitos de promoção evitam contaminação da base estável.
- Aprendizado só circula se for abstraído e versionado.
- Isolamento + documentação de gates desde o primeiro dia de um experimento reduz risco de promoção acidental.
- Contratos explícitos e trace_id mantêm rastreabilidade e separação de responsabilidades em fluxos entre componentes.

## Como distribuir

1. Capturar a lição.
2. Abstrair completamente.
3. Adicionar neste arquivo.
4. Avaliar se aplica ao uso pessoal do GENERAL.

## Novos aprendizados

- 2026-11-13: Gates e canary offline desde o início em experimentos de integração reduzem risco e facilitam handoff.
- 2026-11-13: Contratos + trace_id + responsável único por observação permitem falhar e recuperar sem misturar papéis.
