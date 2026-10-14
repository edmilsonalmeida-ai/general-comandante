# Gates de liberação — v0.2
Não existe aceitação de dados reais nesta etapa.

## Concluídos na fundação
- Modelo de ameaças e segregação de domínios documentados.
- Criptografia autenticada em memória testada com dados sintéticos.
- Isolamento de proprietário, escopos, adulteração, expiração/revogação local testados.
- Manifesto SHA-256 local e logging por lista permitida testados.
- Dependências v0.1 auditadas; sem dependências novas no protótipo.
- v0.1 permanece publicada, funcional e sem alteração por esta etapa.

## Necessários antes da v0.2 de produção
1. Adapter real de identidade e autorização Sites/OAuth testado com duas contas.
2. Consentimento por finalidade e revogação persistente, sem identidade vinda do payload.
3. Cofre local persistente com keychain, backup/recuperação e rotação testados.
4. Retenção/exclusão de cópias de trabalho; preservação explícita dos originais.
5. Bridge de execução local isolado, catálogo fechado de ferramentas e versões.
6. Critérios QC por tipo de arquivo e testes sintéticos de falha.
7. Auditoria independente de autorização, criptografia, logs e dependências.
8. Testes end-to-end de prompt injection, exfiltração, replay e disponibilidade.
9. Política e interface de transferência local → ChatGPT; padrão sem upload.
10. Registro verificável de que todos os gates passaram e autorização explícita
    para o primeiro conjunto de dados reais e seu destino específico.

## Próxima etapa técnica
Implementar e validar o adapter suportado de identidade, mantendo payloads sintéticos;
construir cofre local persistente apenas após definir o sistema operacional disponível.
Nenhum custo ou serviço adicional aprovado/provisionado.
