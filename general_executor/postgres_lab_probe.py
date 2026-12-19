"""Read-only LAB PostgreSQL probe. No provider calls or remote approvals."""
import json
import os
import subprocess

def main():
    if not os.environ.get("PGHOST") or not os.environ.get("PGPASSWORD"):
        raise SystemExit("Missing protected PostgreSQL configuration")
    env = dict(os.environ, PGSSLMODE="verify-full", PGCONNECT_TIMEOUT="5",
               PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=5000")
    query = """SELECT json_build_object('state',state,'provider_calls',provider_calls,
      'cost_microusd',cost_microusd) FROM lab_recovery
      WHERE mission_id='LAB-PERSIST-001'"""
    result = subprocess.run(["psql","-X","-w","-A","-t","-v","ON_ERROR_STOP=1","-c",query],
                            env=env, capture_output=True, text=True, timeout=15)
    if result.returncode:
        raise SystemExit("PostgreSQL read-only probe failed")
    receipt = json.loads(result.stdout)
    if receipt != {"state":"COMPLETED","provider_calls":0,"cost_microusd":0}:
        raise SystemExit("Unexpected LAB receipt")
    print(json.dumps({"event":"postgres_checkpoint_read","fixture_only":True,**receipt}))

if __name__ == "__main__":
    main()
