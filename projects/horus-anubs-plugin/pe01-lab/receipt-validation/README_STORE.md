# HÓRUS ANUBS #91 | candidato de guarda local de recibos

PE-01: ciência verificável, integridade, memória reaproveitável e auditoria. LAB_ONLY, OPERATIONAL_GO=false. Não é ledger financeiro GENERAL, processo de autorização, banco remoto, agente ou plugin publicado. A função é persistir a decisão de admissão estrutural de recibos de metadados públicos/sintéticos e recusar replay no mesmo arquivo SQLite. Nenhum conteúdo clínico, genômico real ou pessoal.

## Base exata e operação offline
Arquivo `receipt_gate.py` recuperado somente por leitura do commit GENERAL
`e96251280738dd4acba5aeb0bf4aee55015ee479`, Git blob
`c58d6191e1ecc20ad0e21baceee4ee0a7a8c2a13`, SHA-256
`12dd90d0474b8fce5509bb4954cab1af65aabf2bc99dc610891c3f3de183e215`.
O candidato confere esse SHA antes de executar o parser local; não modifica o original. Nenhuma consulta a fonte científica ou provedor ocorreu. A validação do pin externo continua sendo requisito, não obtido de um próprio recibo.

A inicialização **só pode ser explícita**, em caminho absoluto canônico, novo diretório 0700 com arquivo 0600, proprietário atual, sem hardlink/symlink. Não reaproveita diretório, inicialização parcial, store faltante ou arquivo corrompido. A CLI retorna store_id randômico: conservar externamente, como referência de identidade (não segredo nem prova de autorização). O operador fornece esse ID em todas as gravações.

```sh
python -B receipt_store.py init --store /caminho/novo/horus-fixture
python -B receipt_store.py record --store /caminho/novo/horus-fixture \
  --store-id <IDENTIDADE_CONFERIDA> --receipt <FIXTURE_LOCAL> <PIN_SHA256_CONFIAVEL>
python -B -m unittest -v test_receipt_store
```
A CLI permite lote de até 128 pares e retorna apenas resultado agregado/minimizado. Não imprime recibos nem dados de fonte.

SQLite: conexão URI mode=rw (sem CREATE), journal DELETE, synchronous FULL,
BEGIN IMMEDIATE, verificação de application_id, user_version, schema exato,
identidade, integridade estrutural e formatos de todas as linhas. Armazena
somente `receipt_id`, `pin` SHA-256, `key_sha256` da tupla semântica e
`scope=LAB_ONLY`, com restrições de unicidade. Não armazena tupla em claro,
PMID/DOI/rs/NCT, data, texto bruto, hashes individuais de respostas ou payload
científico. Transação de lote é atômica. Erros e commits indeterminados recusam
a operação; jamais repetir automaticamente, investigar o store protegido.

## Alcance da prova
17 testes locais distintos do verificador anterior:
- permissões, ausência de recriação, links, identidade errada e schema/linha corrompidos;
- minimização (inspeção de bytes), alteração de recibo/pin, default deny clínico;
- concorrência de conexões (4 concorrentes, 1 efeito), lote com colisão no segundo INSERT sem efeito parcial;
- CLI em processos separados, reabertura e replay;
- perda de ACK após commit real seguida de nova execução bloqueada;
- encerramento abrupto de processo antes de commit (ensaio SQLite local), seguido de única gravação válida;
- alteração do parser base pinado recusada.

O verificador NÃO autentica fonte, data, identidade de operador ou titular,
proveniência do pin, evidência primária, efetiva ausência de processamento/
armazenamento por fornecedor, elegibilidade, leitura integral ou qualidade
científica. Um store antigo restaurado pode aceitar recibos posteriores
novamente; nenhum anti-rollback, counter externo, autenticação de host,
reboot físico, sincronização distribuída ou recuperação entre computadores
foi provado. Modelo de confiança local: diretório e arquivos sob controle
exclusivo do UID operador, sem adversário com o mesmo UID/root ou migração
hostil; verificações de caminho não eliminam TOCTOU contra atacante que já
controla essa conta. Digest de chave semântica minimiza texto, mas pode ser
inferível por tentativa de valores públicos; não é criptografia. Não protege
dados pessoais e não deve recebê-los. A identidade local não substitui ateste
autenticado; copia do banco com mesmo ID não é distinguível.

Sem autorização de execução, associação à memória de agente, migração,
aceitação de dados reais, integração do plugin, deploy ou merge. Revisão
independente necessária antes de qualquer integração LAB; nunca elevar GO
operacional por contagem de testes.
