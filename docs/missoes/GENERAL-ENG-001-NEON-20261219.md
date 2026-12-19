# GENERAL #26 — continuidade e orçamento no PostgreSQL LAB

**Evidência:** conexão ao banco LAB real via conector autenticado; teste do credenciamento Actions não realizado. Sem merge, sem gatilho ativo, sem inferência, custo zero de modelos. Não há promoção, conexão Windows, reinício de host, nem homologação.

## F2: fila, leases, retomada e quarentena

Apliquei `sql/general_lab_queue.sql` em schema separado. Somente a operação tipada `synthetic_readback`; sem payload livre, sem shell, sem grants para o runner. No ensaio `g26-lab-20261219-recover`, dois pedidos de claim simultâneos devolveram 1/0 linhas. Deixei a primeira concessão expirar sem despacho. Outra chamada obteve geração 2; a geração antiga não conseguiu despachar. A nova concluiu e a repetição retornou `complete`. O digest `bbbb…` é um marcador do ensaio, não um recibo de provedor. Na missão `g26-lab-20261219-uncertain`, deixei a concessão vencer após `mark_dispatched`: a varredura mudou o estado para `uncertain`, e o próximo claim não a retomou. Os clientes foram chamadas independentes do conector, não jobs Actions nem dois computadores distintos. Sem adaptador de execução ou reversão automática de resultados incertos.

## F3: reserva atômica no banco, apenas valores fictícios

Apliquei `sql/general_lab_finance_fixture.sql` em outro schema isolado. O bloqueio da linha de orçamento serializa reservas e baixas. Duas solicitações paralelas de 1.300.000 micro-unidades fictícias deram uma reserva e um bloqueio. Estado incerto conservou o valor e não permitiu novo envio. Baixa sintética de 100.000 foi reaproveitada na repetição; nova reserva de 1.900.000 completou exatamente o limite; mais 1 foi negado. A role da futura leitura Actions não recebe acesso ao schema financeiro. Não migrar valores, não transformar estas reservas em crédito de modelos.

## Registro histórico (não é saldo atual)

Três recibos de 09/12: 59 + 373 + 525 = 957 micro-USD calculados no histórico, não comprovante de faturamento. A verificação de 17/12 [run 50011104468](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/50011104468/job/154160684338) registrou apenas saldo positivo suficiente naquele momento, zero inferência e nenhum registro pendente encontrado nos caminhos examinados (zero registros de estado verificados). Não substitui o extrato do provedor ou a conciliação atual. A antiga janela tarifária venceu em 16/12. Fonte de verdade para habilitação: SQLite canônico, legado pertinente, reservas incertas e extrato da conta do GENERAL, conciliados sem oferecer autorização concorrente no SQLite e no PostgreSQL.

## Próximo aceite

Autenticar a administração do GitHub e confirmar proteção do ambiente `lab`; cadastrar credencial dedicada sem exposições, revisar a cadeia #29/#30/#34 e só então habilitar e executar o preflight manual. Depois, validar o adaptador em dois executores independentes e os gates de modo real. #25 permanece condicionada à homologação de #26. Sem ficheiros pessoais ou dados de outros projetos.
