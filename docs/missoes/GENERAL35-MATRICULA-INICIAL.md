# Primeira matrícula no GENERAL LAB

A biblioteca `scripts/general35_pair_owner.py` prepara a primeira geração para GENERAL e Micélio. Somente o operador autorizado do LAB deve usá-la. A integração do código não ativa o cadastro. A biblioteca não abre conexões, não cria credenciais e não adiciona permissões ao host.

## Pré-requisitos do operador

- Confirmar a aprovação e o sucesso da conferência manual do Windows, com origem e versão verificadas. Fixar o compromisso do par recebido pelo canal independente. Nunca aceitar um compromisso informado pelo próprio candidato.
- Usar uma conexão exclusiva do proprietário ao banco vazio na branch lab autorizada do projeto GENERAL. Verificar a identidade do servidor, a branch e o TLS no transporte antes de entregar a conexão à biblioteca. O nome do banco, isoladamente, não distingue cópias de teste. A conexão deve estar ociosa e com autocommit ligado.
- Obter o registro de chaves públicas e os vínculos de processo diretamente do operador do Windows por canal privado autenticado. Manter a conexão administrativa fora dos executores, do serviço de execução e de workflows. Não enviar credenciais, identificadores, arquivos privados ou respostas assinadas ao GitHub ou ao chat.

## Operação

A chamada explícita de `enroll_first` recebe a conexão do proprietário, o compromisso fixado, a referência à revisão e duas funções privadas para leitura e prova de posse. A autoridade do operador e a proteção do transporte são pré-requisitos externos. Os participantes não podem fornecer essas funções. O operador confere o selo com o código do broker, exige novos desafios, repete a leitura do registro e verifica se houve mudança. Um resumo isolado não permite cadastrar ninguém.

A transação exige o esquema com os três gatilhos, dez tabelas protegidas, funções restritas, políticas verificadas e nenhuma matrícula ou atividade anterior. A primeira geração, as duas identidades e os dois vínculos são gravados juntos. Uma divergência na leitura antes da confirmação desfaz a transação. A leitura posterior usa uma nova transação somente de leitura.

Se a confirmação ficar incerta, interromper a gravação e chamar apenas `inspect_first` no mesmo destino, com o compromisso fixado e a leitura privada. Uma diferença de geração, membro, selo ou revogação exige conciliação. Nenhum caminho reativa membros ou troca o cadastro existente. Manter os erros detalhados e os registros no ambiente privado.

## Evidência

A conferência do cadastro retorna somente contagem, geração e a indicação de que faltam as sessões. O aceite operacional depende das sessões assinadas pelo par real, dos recibos de mensagem e resposta, das duas confirmações, da retomada das memórias e das consultas públicas autorizadas. O teste automatizado usa identidades sintéticas e um cluster PostgreSQL descartável. Não fornece evidência de vínculo real.

Para testar em ambiente POSIX sem privilégios com PostgreSQL de teste instalado, execute `GENERAL35_TEST_PG_BIN="$(pg_config --bindir)" python -m unittest discover -s tests -p 'test_general35_pair_owner.py' -v`.
