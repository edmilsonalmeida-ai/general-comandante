# P2 — diagnóstico prospectivo inativo

Base fe4af5a69ffdfe3abca8ac0569e6060971aaaa03. Os runs anteriores (inclusive
52516265210) permanecem STOP. A falha ValueError não localiza a causa:
o produtor antigo descarta stdout/stderr do worker e usa a mesma exceção
genérica para worker morto/timeout; o cliente TLS também usa ValueError.

Estas cópias são **inativas**, sem workflow ou mudança em código vigente.
O CLI candidato recusa todas as operações. Testes simulam somente a
interface de reserva e exercitam processo e pipe local sintéticos.

A proposta preserva os mesmos predicados, código de autorização, TLS,
SQL, commit e readback, com marcadores fixos antes das fronteiras de
efeito. O pipe privado só aceita prefixo exato da sequência e limite de
1024 bytes; nunca transmite exception text. BOOT_UNOBSERVED contempla
falhas de imports/execução anteriores ao primeiro marcador. PERMIT_CALL
ou COMMIT_PENDING pode significar efeito incerto. COMMIT_RETURNED não
substitui readback independente e não autoriza recuperação. READY é
emitido antes do rename; o pai ainda exige marcador físico/signatura.

Próximo gate: revisão independente de integração das mudanças, novos
pins e autorização do titular para uma execução distinta e protegida.
Antes de qualquer nova autorização, reconciliação independente da
permissão anterior (não consumida) e arquivamento/retirada auditável
pelo proprietário sob transação exclusiva, comprovando zero job/lease/
receipt/handoff e login desativado. Não reutilizar, sobrescrever,
apagar ou reativar o permit histórico neste candidato. Nenhum retry
automático, novo gasto, credencial, alteração de ACL ou grants.

Todo código emitido pelo CLI passa por lista fechada (não regex sobre
exception text). Falhas após tentativa de spawn e todos os marcadores
privados, desconhecidos ou inválidos são RECONCILE; jamais indicam
inexistência de efeito. A prova de relocação do pacote é somente local:
18 pins atuais verificáveis, dois substituídos e um novo pin prospectivo
(diagnostic.py), pacote de 19 fontes, CLI ainda desativado. Nenhuma mudança
na extração/ativação do workflow corrente.

O pipe admite opcionalmente uma linha terminal DB somente com SQLSTATE
permitido e os três rótulos exatos da função reserve (P0001). Nenhum
texto de servidor é repassado; valores desconhecidos viram UNKNOWN.
Exit status inteiro limitado −255..255 ou UNKNOWN e natureza do término
são emitidos junto com RECONCILE. Um código não comprova efeito ou causa
histórica. A futura integração deve atualizar o parser externo para o
novo formato fixo, não usar regex livre nem logs de stderr.
