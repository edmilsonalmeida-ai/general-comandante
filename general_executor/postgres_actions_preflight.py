"""Protected, manual GENERAL LAB probe; reads one synthetic record only."""
import json
import os
import re
import subprocess

HOST = re.compile(r"ep-[a-z0-9-]+\.[a-z0-9.-]+\.(?:neon\.tech|neon\.build)\Z")
ROLE = "general_ci_probe"
EXPECTED = {"database":"general_lab","role":ROLE,"read_only":True,
            "state":"COMPLETED","provider_calls":0,"cost_microusd":0}
QUERY = """SELECT json_build_object('database',current_database(),'role',current_user,
'read_only',current_setting('transaction_read_only') = 'on','state',state,
'provider_calls',provider_calls,'cost_microusd',cost_microusd)
FROM public.general_ci_checkpoint_probe"""

def probe(source, call=subprocess.run):
    host = source.get("GENERAL_PGHOST","")
    password = source.get("GENERAL_PGPASSWORD","")
    if source.get("GENERAL_NEON_PREFLIGHT_ALLOWED") != "yes":
        raise ValueError("GENERAL_LAB_APPROVAL_MISSING")
    if (not HOST.fullmatch(host) or not password
        or any(c in password for c in "\r\n\x00") or len(password) > 1024):
        raise ValueError("GENERAL_LAB_CONFIGURATION_MISSING_OR_INVALID")
    env = {"PATH":"/usr/bin:/bin","LC_ALL":"C","PGHOST":host,"PGPORT":"5432",
           "PGDATABASE":"general_lab","PGUSER":ROLE,"PGPASSWORD":password,
           "PGSSLMODE":"verify-full","PGSSLROOTCERT":"/etc/ssl/certs/ca-certificates.crt",
           "PGCONNECT_TIMEOUT":"5","PGAPPNAME":"general-actions-readonly",
           "PGOPTIONS":"-c default_transaction_read_only=on -c statement_timeout=5000"}
    try:
        ret = call(["/usr/bin/psql","-X","-w","-A","-t","-q","-v","ON_ERROR_STOP=1","-c",QUERY],
                   env=env,capture_output=True,text=True,timeout=15)
        if ret.returncode != 0:
            raise ValueError("GENERAL_LAB_CONNECTION_OR_QUERY_FAILED")
        got = json.loads(ret.stdout)
    except (OSError,subprocess.TimeoutExpired,UnicodeError,json.JSONDecodeError):
        raise ValueError("GENERAL_LAB_CONNECTION_OR_QUERY_FAILED") from None
    if (not isinstance(got,dict) or got != EXPECTED
        or type(got["read_only"]) is not bool or type(got["provider_calls"]) is not int
        or type(got["cost_microusd"]) is not int):
        raise ValueError("GENERAL_LAB_UNEXPECTED_RECEIPT")
    return {"event":"GENERAL_ACTIONS_NEON_READONLY","synthetic":True,"sslmode":"verify-full",**got}

def main():
    try:
        print(json.dumps(probe(os.environ),sort_keys=True))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

if __name__ == "__main__":
    main()
