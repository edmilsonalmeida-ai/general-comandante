# GENERAL #35: selo do manifesto P0 (LAB)

O host autorizado deve fornecer, de configuração independente e protegida, `manifest_pin=(versão, digest, geração, época)`. O digest é SHA-256 da representação canônica do manifesto privado validado. A geração inteira monotônica e a época nova precisam sobreviver fora de snapshots da fila. O código não autentica o arquivo sozinho nem impede rollback coordenado da fila, da política, das credenciais e do host.

- O banco gravado como P0 recusa abertura sem manifesto ou sem pin, revisão diferente e qualquer geração antiga. Cada ação confirma o selo na mesma transação; clientes antigos param mesmo se já abertos.
- Para migrar banco antigo sem selo, primeiro pare clientes antigos, derive o pin pela política aprovada e use `adopt_unsealed=True` sob manutenção LAB. O código não consegue classificar um banco sem selo como produção ou fixture; `legacy_fixture=True` é restrito a testes isolados, nunca disponível a usuários/serviços. A adoção apaga grants anteriores, preserva as filas e exige nova concessão explícita.
- Para rotacionar um banco P0, o operador fornece o novo pin (geração maior e época nova) e `rotate_from=pin_anterior`. Alteração e remoção de grants são atômicas; preencher apenas um nome igual de versão não é suficiente. Retire credenciais antigas dos hosts verificadores antes de retomar.
- Na retomada os grants são concedidos explicitamente. Mensagens/recibos são preservados como evidência; mensagens de remetentes removidos ficam indisponíveis para leitura e confirmação. O operador deve reconciliar o conteúdo pendente das identidades ainda ativas antes de conceder acesso. O selo não reautoriza efeitos de plugins ou chamadas pagas.
- Desligue clientes com versões anteriores antes de ativar: o software antigo não verifica o selo. Restrinja o SQLite ao broker confiável; quem pode editar diretamente o banco ou a política faz parte da base de confiança.

Evidência local: 64 testes passaram sobre as alterações, incluindo pin antigo, alteração de conteúdo com versão igual, falta de registro, instâncias abertas desatualizadas, revogação e remetente retirado. Nenhuma identidade real inscrita nem alteração de produção.
