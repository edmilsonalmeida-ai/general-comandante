# HÓRUS #91 – verificador de recibos científicos/sintéticos (candidato inativo)

PE-01: ciência verificável, memória reutilizável, auditoria, autonomia responsável e isolamento. Escopo: LAB_ONLY, OPERATIONAL_GO=false. Sem rede, banco, integração de agentes ou custo. Nenhum dado individual, genômico real ou interpretação clínica. Não é ledger GENERAL nem componente do plugin publicado.

## Contrato
A CLI aceita somente um lote limitado de arquivos JSON locais regulares com pins SHA-256 fornecidos **separadamente por fonte confiável**, nunca autoassinados pelo JSON. Chaves duplicadas, JSON inválido, calendário impossível, identidade desconhecida, tipo/coerção, escopo e ferramentas/fontes fora do catálogo são negados. A enumeração fechada de campos/limites exclui texto livre, interpretação, conteúdo bruto e alegações de elegibilidade. Os identificadores públicos permitidos por ferramenta são sintaticamente validados: PMID/DOI, NCT, rs explícito de consulta sintética (não genótipo); as duas ferramentas sintéticas aceitam somente status catalogado. Nenhum resultado bruto entra neste verificador.

Exemplo com arquivo fixture de teste e pin externo previamente conferido:
```sh
python -B receipt_gate.py --receipt fixture.json <PIN_SHA256_CONFIAVEL>
```
`--receipt PATH PIN` pode ser repetido até 128 vezes na mesma execução. O verificador não imprime conteúdo bruto, identificadores médicos/biológicos, tokens ou logs de consulta: apenas metadados mínimos de validação. A CLI retorna 2 e razão catalogada ao bloquear. SHA-256 do recibo confere integridade dos bytes, não autoria.

O objeto ReceiptSession rechaça IDs, hashes e mesma chave semântica ferramenta/fonte/identificador/instante já vistos. Lote inteiro é validado atomicamente em memória antes de atualizar conjuntos. **Replay apenas dentro do mesmo processo**, não persistente nem distribuído. Não use CLI nova por recibo para alegar replay interprocessos. Sem clock de produção: data é formato/calendário, não autenticação, frescor ou registro oficial. Também não valida a origem do hash da resposta, existência/veracidade do identificador, data de consulta, qualidade científica, armazenamento por fornecedor ou conteúdo do estudo; esses campos são declarações a confrontar com recibo primário oficial sob acesso autorizado. O estado de saída indica source_authenticated=false, source_response_verified=false, full_text_verified=false. O digest de resposta é referência estrutural, não prova de reaquisição.

A mera declaração synthetic_input=true não detecta uso indevido de rsID verdadeiro associado a uma pessoa. Não usar arquivos pessoais. Nenhuma solicitação clínica, aconselhamento ou estudo de eficácia. O critério de aprovação é apenas validade do contrato de metadados, não homologação científica/operacional. Manter em branch/cópia isolada até revisão independente.

## Testes
```sh
python -B -m unittest -v test_receipt_gate
```
11 provas offline com fixtures e CLI: cinco ferramentas allowlisted, DOI, hashes externos, defaults deny, restrições sintéticas, calendário, JSON/duplicatas, replay atômico no processo, DOI case-insensitive, CLI PASS/bloqueios e arquivos regulares/limite. Nada foi enviado aos fornecedores.
