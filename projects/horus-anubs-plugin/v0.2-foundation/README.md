# HÓRUS ANUBS v0.2 alpha — Android sintético

Interface publicada: https://horus-anubs.edmilsonpva.chatgpt.site/cofre
A v0.1 continua como versão homologada do MCP; a v0.2 é demonstração sintética.

## Entregue
- Cofre local do navegador Android usando WebCrypto e localStorage.
- Criação/desbloqueio/bloqueio automático, troca de senha, backup/restauração cifrados.
- Índice autenticado, isolamento por conta/site, exemplos sintéticos e cronologia local.
- Arquitetura, modelo de ameaças, critérios de produção e auditoria de dependências.
- Primitivas Node anteriores preservadas como módulos experimentais, sem serviço próprio.
- Contrato de adapter Sites e consentimento com testes locais.
- 27 testes PASS. Sem novas dependências externas.

## Executar testes
```bash
cd projects/horus-anubs-plugin/v0.2-foundation
npm test
```
Node >=20. Os testes usam identidades fictícias, storage adapter em memória e WebCrypto.
A persistência real em navegador usa localStorage; teste no Android do usuário pendente.
Nenhum arquivo clínico/genômico da conversa foi utilizado.

## Segurança e limites
Senha não vai ao servidor. Chave de dados envolvida com AES-GCM e senha derivada PBKDF2.
Backup cifrado, sem sobrescrever cofre existente. Sem senha não há recuperação pelo servidor.
Limpar dados do navegador pode apagar o cofre; novo backup é necessário após trocar senha.
Não é integração hardware-backed com Android Keystore.
Não certifica um cofre de produção nem segurança integral; auditoria independente pendente.
Nenhuma análise NGS ou aceitação de dados reais; as cinco ferramentas MCP seguem READ_ONLY.
isTrustedIngress no módulo experimental é contrato de servidor, não verificador de headers.
Identidade browser Sites exige ID e email do gateway; não inferir identidade de acesso de serviço.
Validação da sessão real e multiusuário ainda pendentes.

Estado: docs/ANDROID_STATUS.md. Relatórios: tests/RESULTS.json e ../sites-runtime/tests/android-http-results.json.
