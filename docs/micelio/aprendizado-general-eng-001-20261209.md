# Micélio — aprendizado GENERAL-ENG-001 (2026-12-09)

## O que funcionou
- Consolidar #27 (SQLite + 5 turnos) como núcleo e #28 (workflow) como envelope.
- Corrigir modelo GPT inventado (`gpt-6-luna`) antes do live — fail-closed de preços evita gasto cego.
- Bootstrap de ledger que **recusa reinicializar** gasto existente.
- Suite offline 18/18 PASS: retomada, concorrência, teto, fail-closed.

## O que bloqueou L4 live nesta sessão
- Secrets de provedor e ledger persistente **não estão** no ambiente do agente remoto.
- Não há ferramenta segura para injetar chaves do CoordIA sem exposição.
- Critério da Colônia: sem recibo de provedor, não declarar homologação paga.

## Padrão reutilizável
1. Offline sempre primeiro e obrigatório.
2. Ledger único, inteiro (micro-USD), sem criar em silêncio.
3. Dois transportes reais no mesmo transcript (não respostas isoladas).
4. Dossiê jurídico público separado de documentos pessoais.
5. Lacunas declaradas > cobertura fingida.

## Próxima Colônia
- Host WSL com `GENERAL_LEDGER_RECONCILED=1` + secrets → live-synthetic.
- Após recibos: merge #29, fechar #26, operar #25 no privado com tabelas/holerites.
