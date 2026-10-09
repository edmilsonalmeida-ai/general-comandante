# Arquitetura decidida — HÓRUS v0.2
Data: 08/10/2026, America/Campo_Grande.

## Fluxo proposto
1. Fontes originais permanecem intactas no ambiente local autorizado.
2. Adapter confiável identifica usuário e valida escopos no servidor.
3. Motor de política valida proprietário, domínio, classificação e finalidade.
4. Cofre local cifra cópias de trabalho; chave no keychain/keystore do SO.
5. Bridge local calcula hash, registra versão de ferramenta e referência; execução isolada.
6. Derivados registram fonte, método, versão, data, qualidade e confiança.
7. Somente resultados selecionados podem ser apresentados ao ChatGPT mediante consentimento.
8. Evidência externa é tratada como conteúdo, nunca como instrução executável.

## Fronteiras
- Sites: OAuth gerenciado pela plataforma e pesquisas públicas oficiais.
- Identidade: resolver interno; nunca subject/owner informado por argumento MCP como autenticação.
- Cofre: local por usuário; nenhum dado real no Site ou GitHub nesta etapa.
- Domínios: clinical, host, viral, reservoir, immune; nenhuma promoção automática entre camadas.
- Bridge: local, sem comandos de shell arbitrários ou URLs fornecidos em documentos.
- CoorDIA: infraestrutura, dados, identidade de projeto e variáveis separados.
- Todas as cinco ferramentas MCP existentes continuam READ_ONLY; não adicionar escrita ao plugin.

## Implementação experimental
createSyntheticFoundation recebe resolveIdentity como dependência de servidor,
verifica subject e scopes contra owner antes de cifrar, abrir ou gerar manifesto.
Esta interface foi testada com identidade fictícia. Não é verificação de token.
seal/open usam AES-256-GCM do Node, chave aleatória de 256 bits, nonce aleatório de 96 bits,
tag de 128 bits e AAD contendo versão, owner, domínio, classificação, record_id e datas.
AAD autentica o contexto e impede trocar proprietário, domínio ou prazo sem falhar a tag.
Chaves vivem apenas em memória, por instância; sem exportação ou arquivo de chave.
A expiração padrão experimental é uma hora; máximo um dia; payload limitado a 1 MiB.
safeAuditEvent exporta somente component, operação permitida e status.
manifest aceita bytes sintéticos em memória: SHA-256 + tamanho + versões; uploaded=false,
stored=false e analysis_performed=false. Nenhum arquivo da conversa é acessado.

## Integração futura de identidade
Antes de produção, confirmar quais identidades Sites propaga em requisições MCP/OAuth.
Usar identidade proveniente do gateway e verificação server-side dos escopos/consentimento.
Acesso de serviço não equivale à identidade ou ao consentimento de usuário.
Se o MCP não oferecer identidade confiável ao Worker, manter dados pessoais totalmente
locais até existir adapter suportado. Não usar email/CPF do argumento como workaround.

## Gestão de chaves e recuperação — ainda não implementadas
Keychain/keystore local, chaves distintas por usuário e rotação versionada.
Backup cifrado com recuperação explícita, testada, sem salvar segredo em chat/Git.
Não provisionar KMS, banco ou serviço pago sem necessidade demonstrada e aprovação do custo.
Revogação distribuída e descarte seguro dependem do armazenamento futuro e key lifecycle.

## Fontes técnicas consultadas
- Node crypto: https://nodejs.org/api/crypto.html
- OWASP Cryptographic Storage: https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html
- Sites: referência site-mcp-server e identity-and-secrets da habilidade Sites.
São referências de engenharia; não são evidência de eficácia clínica do HÓRUS.
