# GENERAL #35: canal persistente LAB

O diário e a caixa postal são componentes separados e reaproveitam o padrão de transações curtas e idempotência do B1, sem compartilhar seu banco ou modificar #25/#26. A caixa postal guarda apenas referências opacas, bindings canônicos e recibos. Não despacha ações, não envia nada a fornecedores, não faz onboarding automático e não substitui controles de efeito externo. Pendência ou falha de ACK nunca autoriza repetir um plugin sem reconciliar o efeito.

O host autorizado é responsável pelo banco privado, pelo controle de acesso ao processo e pela validação da sessão e de escopo de cada ação, incluindo namespace LAB, binding e ação, frescor e autoria dos recibos. O autorizador injetado deve falhar fechado, operar localmente, sem efeitos e concluir rapidamente (pode ser chamado dentro de transação). O carregador só pode apontar para referências LAB aprovadas; não deve interpretar referências como shell, URLs ou conteúdo a executar. A revogação impede novos envios e ACKs para o plugin; não revoga acessos externos já concedidos. Não expor a interface como API pública. Identidades do cadastro são opacas; nenhuma credencial integra o banco.

Sem autoridade verificada e consentimento não registrar integrantes reais. Testes usam processos locais, sessões efêmeras controladas por fixture e SQLite temporário; não provam identidade de câmaras externas, independência de fornecedores, aprendizado nem prática com plugin externo. Na fase atual, o banco de laboratório é temporário e removido após testes; uma instalação futura precisa de política aprovada de retenção, backup, revogação de identidade e auditoria antes de armazenar evidência real.

Execução offline: `python -m unittest discover -s tests -p "test_learning_*35.py" -v`.
