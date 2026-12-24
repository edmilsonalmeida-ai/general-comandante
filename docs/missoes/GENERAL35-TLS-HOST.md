# GENERAL LAB — autenticação do host e TLS no Neon

Escopo: missões #26/#35, host restrito, não identidade permanente. Revisão 24/12/2026.

## Contrato atualizado

Fontes primárias: [Neon — Check that a connection is encrypted](https://neon.com/docs/connect/connect-securely#check-that-a-connection-is-encrypted), atualizada 18/12/2026; [PostgreSQL libpq connection status](https://www.postgresql.org/docs/current/libpq-status.html) e [connection parameters](https://www.postgresql.org/docs/current/libpq-connect.html). O proxy Neon termina TLS nas conexões diretas e pooled. Portanto o PostgreSQL no compute pode reportar pg_stat_ssl.ssl=false; isso não mede o TLS do cliente.

O workflow canônico general35-host-auth-lab.yml roda somente na main, após despacho manual e revisão do ambiente lab. A versão atual usa a biblioteca libpq do sistema, diretamente, em core/general35_client_tls.py. PQconnectdbParams recebe parâmetros explícitos e separados (sem concatenação da senha), hostname Neon validado, usuário/database fixos, password protegido, sslmode=verify-full, CA do sistema, GSS desativado, conexão com timeout e default_transaction_read_only. Na mesma PGconn, confirma role/host/porta/db, uso de senha, PQsslInUse e versão TLS1.2 ou TLS1.3/cipher; executa SELECT somente leitura e valida JSON booleano único. Nenhuma saída de PQerrorMessage ou credenciais; o resultado só contém booleanos, contador zero e estado binding_proven=false. A linha pg_stat_ssl deve existir; backend_ssl é diagnóstico.

## Evidência anterior preservada

- [Diagnóstico #73](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51584978935/job/159436060084): conexão e SELECT verify-full sucederam, role/sessão/base/read-only/login restrito passaram, backend_ssl=false, exit 1 pelo critério incompatível (documentado pelo Neon).
- [Validação #74](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51642401939/job/159628045403): conexão/SELECT executados; parser de conninfo não reconheceu a evidência textual, exit 1. Resultados anteriores não promovidos a PASS. O formato de conninfo varia conforme versão; a função libpq elimina dependência da apresentação de psql.
- Testes: fixture PostgreSQL descartável sem dados externos, TLS com CA/certificado local e verificação de hostname; rejeição de hostname, CA e senha incorretos. A CI deve executar todos os quatro testes reais antes de nova aprovação.

## Aceitação operacional

Todos os predicados SQL exceto backend_ssl devem ser true, client_tls_confirmed, libpq_verify_full_connection_succeeded e password_authentication_confirmed devem ser true; provider_calls=0; binding_proven=false. Preservar revisão nativa e não ampliar grants. A prova é da conexão cliente ao proxy Neon e da autenticação host, não TLS até o compute, não prova de posse do agente, entrega, memória, aprendizagem ou homologação BOUND. Nenhuma chamada paga, nenhum dado privado, nenhuma alteração de produção.
