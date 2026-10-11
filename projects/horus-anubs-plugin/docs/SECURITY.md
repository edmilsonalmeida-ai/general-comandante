# Segurança e governança v0.1

- READ_ONLY.
- SANDBOX_ONLY para dados pessoais.
- Sem banco de dados.
- Sem cookies, tokens ou credenciais.
- Sem armazenamento intencional de payloads.
- APIs externas públicas: ClinicalTrials.gov e NCBI.
- Toda saída deve registrar fonte, data, método e confiança quando disponíveis.
- Nunca declarar elegibilidade definitiva para ensaio.
- Nunca recomendar interrupção de TARV fora de protocolo aprovado e supervisionado.
- GitHub contém somente código, schemas, documentação e dados sintéticos.

## Antes de dados reais
v0.2 deverá implementar OAuth 2.1 ou equivalente, autorização por usuário, armazenamento criptografado, segregação por domínio, logging sem PHI/genômica, política de retenção/exclusão, auditoria de dependências e threat model de prompt injection.
