# Dois executores novos no GENERAL LAB

O par começa com identificadores aleatórios e espaços de memória vazios. O primeiro coordena e o segundo confere as observações. Ambos leem o pacote público C2–C5 como fonte externa. Nenhum recebe autoria, credencial ou histórico de conversas anteriores. A validação local dos quatro arquivos e das 19 observações comprova integridade. A revisão independente da origem continua separada.

## Preparação de cada processo

O operador instala o código revisado e as dependências de `requirements-broker35.txt` em caminho confiável somente para leitura. Reserva uma conta POSIX sem privilégio e uma pasta privada persistente de modo 0700 para cada executor, em domínios separados. Os executores não recebem credenciais do PostgreSQL, token do GitHub nem chaves de provedores. Usar duas pastas da mesma conta só é adequado ao ensaio com chaves descartáveis.

Em cada conta o comando de preparação é `python -m general_executor.worker35 provision general PASTA_PRIVADA` ou `python -m general_executor.worker35 provision micelio PASTA_PRIVADA`. A saída deve seguir diretamente para o operador em canal privado. O comando cria um identificador e uma chave Ed25519 de modo 0600 uma única vez. Falha se o arquivo já existir. Não sincronizar a pasta com Git, artefatos, logs ou chat. Um arquivo em disco requer armazenamento protegido pelo host.

O operador confere por canal independente o executor instalado e a chave pública. Fixa o par de identificadores, os vínculos de execução, as duas chaves e os novos espaços de memória no registro privado. Um candidato reportado pelo processo não pode autorizar a própria matrícula. O registro e a liberação da geração no banco exigem o procedimento aprovado do host. Este pacote não altera permissões, tabelas, workflows ou inventário público.

## Ciclo controlado

1. O host confere o manifesto, a geração, a época e os dois vínculos independentes. O escopo deste piloto usa apenas `broker35` e `fontes44.deepseek_preparar`. A lista permitida do host contém apenas essa ferramenta local e o conjunto de autorizações de rede permanece vazio.
2. O host cria `Task.load` com os IDs privados, o mesmo UUID de missão durante toda a retomada, o selo do broker e a pasta `docs/missoes/receipts`. Em canal autenticado e privado inicia `python -m general_executor.worker35 step FUNCAO PASTA_PRIVADA`. O processo de lançamento autentica o executor, protege os dois sentidos do canal e limita tempo e tamanho da leitura. O operador deve fixar comandos, diretórios e versão, sem repassar argumentos de um cliente externo.
3. O host cria um `Link` novo por sessão com o vínculo já verificado pelo transporte. `core.colony_pipe35.drive` consome o canal. O desafio de abertura é um UUID aleatório. A assinatura, geração, selo, sessão, operação e destino são validados a cada passo. O processo lê só a projeção da tarefa. Os recibos de leitura do banco cobrem o resultado original antes da projeção.
4. GENERAL prepara o lote sintético local e envia a referência dos arquivos. Micélio verifica os arquivos, prepara o mesmo lote por sessão própria, responde e confirma o pedido. GENERAL confirma a resposta. Na retomada os dois conferem as referências, a reserva, o resultado e os dois reconhecimentos. A operação nunca envia o lote ao DeepSeek.
5. Uma reserva sem resultado confirmado devolve `RECONCILE`. Não redespachar. Após interrupção de abertura ou encerramento, confrontar os recibos da geração com os dados da sessão, conforme `core/colony_lifecycle_reconcile35.py`. Os estados do processo são informativos. Só os recibos verificados do host podem fundamentar a homologação.

## Reprodução sem segredos

Em ambiente POSIX sem privilégio, com PostgreSQL de teste, execute a partir da raiz do repositório.

```sh
GENERAL35_TEST_PG_BIN="$(pg_config --bindir)" python -m unittest discover -s tests -p 'test_colony_pair35.py' -v
```

O teste nativo usa um cluster PostgreSQL descartável, chaves temporárias em duas pastas e cinco processos de trabalho sob um único usuário de CI. Um processo é encerrado após o banco confirmar o fechamento e antes de receber o retorno. A verificação exige retomada pelos dois lados, duas confirmações, zero sessões abertas, nenhuma repetição de ferramenta e recusa após revogação. As chaves e o cluster são descartados. Este ensaio não inscreve identidades permanentes, não usa Neon e não comprova isolamento entre máquinas. Para interromper o piloto, parar o lançador e reconciliar recibos pendentes pelo host antes de qualquer rotação.
