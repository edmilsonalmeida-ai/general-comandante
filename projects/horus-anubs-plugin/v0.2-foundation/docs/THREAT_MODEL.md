# Modelo de ameaças — v0.2
Escopo: protótipo sintético local; Site v0.1 não alterado.

| Ameaça | Controle proposto/experimental | Evidência e pendência |
|---|---|---|
| Outro usuário acessa envelope | owner comparado a subject antes de open; AAD por owner | teste PASS; adapter OAuth real pendente |
| Falsificação de subject/headers | identidade apenas do adapter confiável | contrato; integração gateway ainda pendente |
| Alteração de ciphertext/tag/contexto | AES-GCM + AAD | testes de adulteração PASS |
| Reuso de nonce | nonce aleatório novo por seal | teste de diferença; orçamento/rotação de chave em produção pendente |
| Chave no Git/chat/logs | chave aleatória em memória; nunca exportada pelo módulo | código sem persistência; keychain e recuperação pendentes |
| Vazamento por logs | lista permitida de campos/valores; sem payload/owner | teste PASS; logging plataforma exige avaliação própria |
| Prompt injection em artigos/documentos | conteúdo não controla identidade, escopos ou endpoints | desenho; testes end-to-end de conteúdo ainda pendentes |
| Exfiltração via bridge | nenhum fetch, upload, shell ou leitura de arquivo no protótipo | módulo local; executor isolado ainda não existe |
| Confusão entre genoma hospedeiro, HIV, reservatório e clínica | domain enum; AAD impede troca | testes PASS; análise multidimensional futura |
| Dados reais rotulados synthetic | proibição de ingestão; interface experimental não publicada | limitação explícita; rótulo não é detector |
| Expiração/retirada de acesso | expires_at autenticado; revoke local | testes PASS; não é destruição de cópias |
| Vulnerabilidade de dependências | lockfile + npm audit; nenhuma dependência nova neste módulo | zero achados na data; não prova ausência de falhas |
| Perda de chave/sessão | chave efêmera, sem armazenamento | limitação intencional; recuperação futura necessária |
| DoS/tamanho de entrada | limite de 1 MiB antes de cifrar/manifesto | testes PASS; quotas/rate limit/revogação limitada pendentes |

## Limites do modelo
O processo local e o adapter são parte da base confiável. Comprometimento do host
ou de um resolver malicioso pode comprometer o usuário. JavaScript não garante
eliminação de todas as cópias em memória. Nenhum dado real será aceito antes dos gates.
Nenhum resultado permite diagnóstico, elegibilidade definitiva ou previsão de cura.
