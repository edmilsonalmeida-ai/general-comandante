# P2 comparator proposal — inactive, no cost

52522886709 reached TLS_CONNECT and stopped before CONNECTED, SQLSTATE
UNKNOWN. Existing preflight and external role readback are valid but do
not establish the cause. This distinct prospective test uses only the
already proven restricted general35_host credential (same secret name
as #159), same interpreter, held signed libpq18.7 manifest and P2
transport parameters. One application connect call, startup read-only
option, no SQL/session/lease/permit/key action; close before success.
The role comparison changes role and read-only startup option, and
cannot prove the temporary-role password or actual reserve succeeds.
Do not re-enable that role or touch its preserved unconsumed permit.

Classifications are finite diagnostic message-shape categories, not
authoritative causal attribution. They use exact literals from
PostgreSQL REL_18_7:
- https://github.com/postgres/postgres/blob/REL_18_7/src/interfaces/libpq/fe-connect.c#L2269-L2311
- https://github.com/postgres/postgres/blob/REL_18_7/src/interfaces/libpq/fe-connect.c#L3588-L3598
- https://github.com/postgres/postgres/blob/REL_18_7/src/interfaces/libpq/fe-secure-openssl.c#L1324-L1333
- https://github.com/postgres/postgres/blob/REL_18_7/src/interfaces/libpq/fe-auth.c#L418-L481
- https://github.com/postgres/postgres/blob/REL_18_7/src/interfaces/libpq/fe-auth.c#L962-L980

Additional exact platform suffixes are documented by
https://learn.microsoft.com/windows/win32/api/ws2tcpip/nf-ws2tcpip-getaddrinfow
and https://docs.openssl.org/master/man3/X509_STORE_CTX_get_error_depth/ .
Different locale, wrappers, several errors, unexpected text, secret
in message, invalid address, or unknown SQLSTATE are not interpreted.
No exception text, hostname, IP, password or raw details are emitted.

Only a manual inactive workflow .example is supplied. No active workflow was created. Source manifest reuses all
22 reviewed #182 package pins and adds comparator. Only a later
separately ratified protected manual workflow may stage these pinned
bytes and pass the two existing LAB secrets to the isolated parent.
No temp-role password or other secrets. No automatic retry or dispatch.

The actual loaded libpq handle/version and held manifest match #182;
this comparator does not repeat #159's full DLL census. One application
connect invocation; psycopg 3.3.11 may internally attempt more than one
resolved address, as its connection implementation documents. No
application retry, SQL, key or temporary role use. Typed ConnectionTimeout
is distinguished only for the exact known timeout message; a mixed or
unknown message remains UNKNOWN. Exact server auth and login refusals
for general35_host are message shape indicators, not historical
attribution. Official sources:
- https://github.com/postgres/postgres/blob/REL_18_7/src/backend/libpq/auth.c#L253-L258
- https://github.com/postgres/postgres/blob/REL_18_7/src/backend/utils/init/miscinit.c#L806-L810
- https://github.com/psycopg/psycopg/blob/3.3.11/psycopg/psycopg/connection.py#L91-L125
- https://github.com/psycopg/psycopg/blob/3.3.11/psycopg/psycopg/generators.py#L55-L94 (two fixed single-error wrappers only).
