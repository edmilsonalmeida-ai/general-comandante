# GENERAL LAB — autenticação do host e TLS no Neon

**Escopo:** missões #26/#35; host restrito, não identidade permanente. Revisão 24/12/2026.

## Contrato atualizado

Fonte primária: [Neon, Connect to Neon securely — Check that a connection is encrypted](https://neon.com/docs/connect/connect-securely#check-that-a-connection-is-encrypted), atualização 18/12/2026. O proxy termina TLS nas conexões diretas e pooled. Por isso, a sessão PostgreSQL no compute pode reportar `pg_stat_ssl.ssl=false`; esse valor não mede a proteção da conexão externa. [Documentação libpq](https://www.postgresql.org/docs/current/libpq-connect.html) explica a precedência de GSS em relação a TLS quando habilitado.

O workflow canônico `general35-host-auth-lab.yml` usa o segredo protegido existente do ambiente lab, hostname Neon validado, conta dedicada, `PGSSLMODE=verify-full`, CA do sistema, GSS desabilitado e mesma sessão `psql` para `\\conninfo` e SELECT somente leitura. Exige uma linha de TLSv1.2/1.3 válida, JSON único com booleanos de role/sessão/database, transação e default read-only, login restrito e existência da linha em pg_stat_ssl. O campo backend_ssl é diagnóstico, não substitui a prova TLS do cliente. Saída bruta, nome do host e credenciais não vão aos logs. Nenhuma mudança de permissão, escopo, revisão nativa, runner ou custo.

## Evidência anterior preservada

[Diagnóstico #73](https://github.com/edmilsonalmeida-ai/general-comandante/actions/runs/51584978935/job/159436060084): login e consulta com verify-full, role restrita e read-only passaram; backend_ssl=false, backend_ssl_row=true. Exit 1, inalterado. A documentação oficial confirma a causa do predicado falso. O workflow de detalhe #73 permanece preservado como diagnóstico histórico; use o workflow canônico corrigido para validações futuras.

A autenticação do host não comprova TLS até o compute nem posse, identidade, sessão, memória, entrega ou execução BOUND de GENERAL/Micélio. O contador provider_calls permanece zero. Não habilitar novos gastos, production ou gatilhos.

## Operação e aceitação

1. Executar somente no branch main, por despacho manual e aprovação do ambiente lab.
2. O recibo sanitizado deve indicar client_tls_confirmed=true, libpq_verify_full_connection_succeeded=true e todos os demais predicados exigidos, provider_calls=0 e binding_proven=false.
3. Qualquer evidência ausente, duplicada, inválida ou role/escrita incompatível falha sem expor detalhes.
4. A homologação dos agentes depende de credenciais individuais protegidas e atestado de posse, não deste recibo.
