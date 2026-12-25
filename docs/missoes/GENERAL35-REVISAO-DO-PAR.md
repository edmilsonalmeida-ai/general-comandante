# Conferência dos executores instalados no GENERAL LAB

O instalador [#82](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51673755505/job/159732227656) já concluiu. Não execute a instalação novamente. O fluxo manual `GENERAL LAB review existing WSL pair` reabre as duas contas no mesmo Windows com WSL, sob revisão do ambiente lab. Não aceita parâmetros, credenciais ou imagens externas. Não cria usuários, chaves nem registros. A conta do host continua sendo uma autoridade comum aos dois processos.

## Evidência de posse e ensaio local

1. O lançador verifica a identidade do repositório, o titular, a branch principal, a primeira tentativa, o runner e a integridade do script pelo SHA-256. O programa confere o cadastro privado do operador, as contas, os grupos, os proprietários, as permissões e os 26 arquivos instalados. Cada processo abre somente a sua chave existente com criação desativada.
2. O host calcula uma proposta de vínculo com os dois identificadores, suas chaves públicas fixadas pelo operador, contas, espaços de memória separados e capacidades delimitadas. O cálculo antecipa o formato do selo do broker. A proposta é transitória e não altera o inventário, os privilégios ou o estado no banco.
3. Antes do ensaio local, o host exige a assinatura de um desafio aleatório por cada executor e recusa a assinatura cruzada. O desafio cobre função, identidade, conta, instalação, geração, época, execução e resumo da proposta. O segundo par de desafios exige conferir as 19 observações de C2 a C5 e preparar os 14 casos sintéticos por processo, com resultado fixo e envio desativado. Não há consulta externa dos agentes nesta etapa.
4. Uma nova leitura do registro e do pacote deve coincidir com a leitura inicial. A saída pública contém dois resumos SHA-256 agregados e indicadores de estado. Os identificadores privados, os registros, os valores assinados e as assinaturas ficam no computador. O compromisso do par é estável para a mesma proposta. O resumo das provas varia a cada rodada.

## Critérios de continuidade

A aprovação da conferência comprova posse local e preparo sem envio. O valor `binding_proven=false` continua obrigatório. O operador precisa conferir o compromisso recebido por canal independente antes de usar a proposta privada. Uma divergência suspende o procedimento. A matrícula inicial exige acesso administrativo separado, transação única no LAB vazio, leitura das duas identidades e verificação do selo. O login restrito do broker não recebe privilégios de matrícula.

O teste operacional exige sessões assinadas aceitas pelo broker, pergunta, resposta, duas confirmações, encerramento, nova abertura, conferência das duas memórias e recibos. As únicas operações externas propostas são as consultas públicas delimitadas do IBGE e SIDRA, sob autorização e registro de resultado. O preparo local não equivale a uma consulta externa ou avaliação por modelo. Preservar a revisão independente, as regras de retomada e a separação dos projetos.

Para reproduzir o teste local em uma conta sem privilégios, execute `python -m unittest discover -s tests -p 'test_general35_pair_review.py' -v`. Os testes usam chaves descartáveis e nunca enviam o fluxo ao Windows.
