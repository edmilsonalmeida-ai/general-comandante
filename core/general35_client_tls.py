"""Read-only Neon host validation: libpq status, not psql display formats."""
import ctypes as C
import json
import os
import re
import sys

SQL = b"""SELECT json_build_object(
 'role_matches',current_user='general35_host',
 'session_matches',session_user='general35_host',
 'database_matches',current_database()='general_lab',
 'transaction_read_only',current_setting('transaction_read_only')='on',
 'default_read_only',current_setting('default_transaction_read_only')='on',
 'login_restricted',EXISTS(SELECT 1 FROM pg_roles WHERE rolname=current_user AND rolcanlogin AND NOT rolsuper AND NOT rolbypassrls AND NOT rolcreaterole AND NOT rolcreatedb AND NOT rolreplication AND NOT rolinherit),
 'backend_ssl_row',EXISTS(SELECT 1 FROM pg_stat_ssl WHERE pid=pg_backend_pid()),
 'backend_ssl',EXISTS(SELECT 1 FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
);"""
SQL_KEYS = frozenset(("role_matches","session_matches","database_matches","transaction_read_only","default_read_only","login_restricted","backend_ssl_row","backend_ssl"))
class HostGateError(Exception):
    pass

def _require(condition, reason):
    if not condition:
        raise HostGateError(reason)

def _unique(pairs):
    out = {}
    for k, v in pairs:
        _require(k not in out, "diagnostic_duplicate_key")
        out[k] = v
    return out

def _parse(raw):
    _require(isinstance(raw, bytes) and 0 < len(raw) <= 4096, "diagnostic_shape")
    try:
        result = json.loads(raw, object_pairs_hook=_unique)
    except (ValueError, UnicodeError):
        raise HostGateError("diagnostic_shape") from None
    _require(type(result) is dict and set(result) == SQL_KEYS and all(type(v) is bool for v in result.values()), "diagnostic_shape")
    return result

def _library():
    lib = C.CDLL("libpq.so.5")
    p, s, i = C.c_void_p, C.c_char_p, C.c_int
    def sig(name, result, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = result, list(args)
    sig("PQconnectdbParams", p, C.POINTER(s), C.POINTER(s), i)
    sig("PQstatus", i, p)
    for name in ("PQhost","PQdb","PQuser","PQport"):
        sig(name, s, p)
    sig("PQconnectionUsedPassword", i, p)
    sig("PQsslInUse", i, p)
    sig("PQsslAttribute", s, p, s)
    sig("PQexec", p, p, s)
    for name in ("PQresultStatus","PQntuples","PQnfields"):
        sig(name, i, p)
    sig("PQgetisnull", i, p, i, i)
    sig("PQgetlength", i, p, i, i)
    sig("PQgetvalue", s, p, i, i)
    sig("PQclear", None, p)
    sig("PQfinish", None, p)
    return lib

def _connect_and_query(host, port, password, ca, *, _fixture_hostaddr=None, lib=None):
    """Host is validated by production entrypoint; explicit hostaddr only for local TLS tests."""
    lib = _library() if lib is None else lib
    values = {"host":host, "port":port, "user":"general35_host", "dbname":"general_lab",
              "password":password, "sslmode":"verify-full", "sslrootcert":ca,
              "gssencmode":"disable", "connect_timeout":"10",
              "options":"-c default_transaction_read_only=on -c statement_timeout=10000"}
    if _fixture_hostaddr is not None:
        _require(_fixture_hostaddr == "127.0.0.1", "invalid_fixture")
        values["hostaddr"] = _fixture_hostaddr
    else:
        values["hostaddr"] = ""  # ambient PGHOSTADDR is removed by main
    keys = (C.c_char_p * (len(values)+1))(*(k.encode() for k in values), None)
    vals = (C.c_char_p * (len(values)+1))(*(v.encode() for v in values.values()), None)
    conn = lib.PQconnectdbParams(keys, vals, 0)
    _require(bool(conn), "connection_unavailable")
    try:
        _require(lib.PQstatus(conn) == 0, "connection_or_certificate_failed")
        _require(lib.PQhost(conn) == host.encode() and lib.PQport(conn) == port.encode()
                 and lib.PQdb(conn) == b"general_lab" and lib.PQuser(conn) == b"general35_host", "connection_identity_mismatch")
        _require(lib.PQconnectionUsedPassword(conn) == 1, "password_authentication_unproven")
        _require(lib.PQsslInUse(conn) == 1, "client_tls_unproven")
        protocol = lib.PQsslAttribute(conn,b"protocol")
        cipher = lib.PQsslAttribute(conn,b"cipher")
        _require(protocol in (b"TLSv1.2", b"TLSv1.3") and isinstance(cipher,bytes) and re.fullmatch(rb"[A-Za-z0-9_-]{1,128}",cipher) is not None,"client_tls_attributes_invalid")
        result_handle = lib.PQexec(conn,SQL)
        _require(bool(result_handle), "query_failed")
        try:
            _require(lib.PQresultStatus(result_handle) == 2 and lib.PQntuples(result_handle) == 1
                     and lib.PQnfields(result_handle) == 1 and lib.PQgetisnull(result_handle,0,0) == 0
                     and 0 < lib.PQgetlength(result_handle,0,0) <= 4096, "query_shape_invalid")
            result = _parse(lib.PQgetvalue(result_handle,0,0))
        finally:
            lib.PQclear(result_handle)
        result.update(client_tls_confirmed=True, libpq_verify_full_connection_succeeded=True,
                      password_authentication_confirmed=True, endpoint_pooler_name="-pooler." in host,
                      provider_calls=0,binding_proven=False)
        return result
    finally:
        lib.PQfinish(conn)

def passed(result):
    return (all(result.get(k) is True for k in (SQL_KEYS-{"backend_ssl"}) |
                {"client_tls_confirmed","libpq_verify_full_connection_succeeded","password_authentication_confirmed"})
            and type(result.get("backend_ssl")) is bool and type(result.get("provider_calls")) is int
            and result["provider_calls"] == 0 and result.get("binding_proven") is False)

def main():
    # Do not print exceptions, connection params or PQerrorMessage.
    try:
        host, password = os.environ.get("PGHOST",""), os.environ.get("PGPASSWORD","")
        _require(re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.neon\.tech",host) is not None and bool(password), "configuration_invalid")
        for key in ("PGSERVICE","PGSERVICEFILE","PGHOSTADDR"):
            os.environ.pop(key,None)
        ca = "/etc/ssl/certs/ca-certificates.crt"
        _require(os.path.isfile(ca) and os.access(ca,os.R_OK),"ca_unavailable")
        report = _connect_and_query(host,"5432",password,ca)
        print(json.dumps(report,sort_keys=True))
        return 0 if passed(report) else 1
    except HostGateError as e:
        print("HOST_GATE:", str(e))  # reasons in this module are fixed, never provider strings
        return 1
    except Exception:
        print("HOST_GATE: internal_failure")
        return 1

if __name__ == "__main__":
    sys.exit(main())
