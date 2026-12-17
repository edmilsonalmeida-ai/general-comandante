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
3. CI hospedado só offline. Provisão do banco não atesta conciliação e não abre o portão pago.
4. Dois transportes reais no mesmo transcript (não respostas isoladas).
5. Dossiê jurídico público separado de documentos pessoais.
6. Lacunas declaradas > cobertura fingida.

## Próxima Colônia
- Host WSL com `GENERAL_LEDGER_RECONCILED=1` + secrets → live-synthetic.
- Após os recibos e a revisão independente, avaliar homologação e fechamento de #26. Não fazer merge ou envio de documentos pessoais automaticamente.
