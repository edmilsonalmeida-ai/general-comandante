"""One protected continuation of the already stopped D2; no provider, replay,
enrollment, grant, or original write. No source plaintext in CI.
"""
import os,sys,re,json
from core import p2_retention_carry_host35 as host,p2_retention_carry_storage35 as st
from core import p2_retention_carry_coordinator35 as co,p2_retention_journal35 as d,p2_journal35 as j
from core.ring9_runtime import require
from scripts.general35_retention_lab import EXPECTED,SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import binding,APP
from scripts.general35_session_lab import connect_host,exclusive
from scripts.general35_retention_carry_windows import WindowsCarryRing

STAGE='ENVIRONMENT'
def run(conn,channels,pins):
    global STAGE
    STAGE='LEASE';exclusive(conn);row=conn.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,lambda:conn);channels.ring=ring
    STAGE='RECONCILE'
    with host.read_carry(conn,broker,lease=lease) as admission:
        require(admission.summary['matched_committed_receipts']==2 and admission.summary['remaining_effects']==34
                and admission.summary['opaque_legacy_unresolved']==2 and sum(map(len,admission.opaque_by_role.values()))==4
                and sum(bool(v) for v in admission.opaque_by_role.values())==2 and admission.verify_original() is True)
        STAGE='CARRY_COORDINATE'
        with st.recovery_storage(admission.origin.base,admission.lease,admission.verify_original) as store:
            result,ledger=co.coordinate(conn,broker,channels,admission,store)
            STAGE='CARRY_READBACK'
            with store.connection(ledger.ident,readonly=True) as db:
                db.execute('BEGIN');m,_,state,chain,issues,rows,pending,summary=d.audit(db)
                require(state=='COMPLETE' and len(rows)==36 and len(issues)==9 and pending is False
                        and j.pack(result)==summary and j.pack(m['identity'])==j.pack(ledger.ident)
                        and [[j.sha(j.pack(rows[n][0])),j.sha(j.pack(rows[n][1]))] for n in (0,1)]==m['carry']['carried']
                        and type(chain) is str and re.fullmatch('[0-9a-f]{64}',chain))
                store.verify(ledger.ident)
            STAGE='CARRY_ORIGINAL_RECHECK';require(admission.verify_original() is True and admission.lease() is True)
            STAGE='CARRY_ACTOR_RECHECK';require(channels.d2_inventory()==pins and admission.lease() is True)
            return {**result,'journal_chain_sha256':chain,'original_chain':admission.summary['original_chain'],
                    'original_file_sha256':admission.summary['file_sha256'],
                    'original_file_identity_sha256':admission.summary['file_identity_sha256'],
                    'carried_receipt_set_sha256':admission.summary['pending_receipt_set_sha256'],
                    'carry_admission_verified':True,'carried_opaque_legacy_unresolved':2,
                    'all_opaque_legacy_unresolved':sum(map(len,admission.opaque_by_role.values())),
                    'original_unchanged':True,
                    'historical_gen1_receipts':77,'baseline_gen2_receipts':231,
                    'signer_process_channels_verified':9,'provider_calls':0,'paid_usd':0,'operational_go':False}
def launch():
    global STAGE
    STAGE='ENVIRONMENT'
    try:
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and all(os.environ.get(k)==v for k,v in EXPECTED.items()) and os.environ.get('RUNNER_DEBUG')!='1')
        require(re.fullmatch('[0-9a-f]{40}',os.environ.get('GITHUB_SHA',''))
                and re.fullmatch('[1-9][0-9]{0,19}',os.environ.get('GITHUB_RUN_ID','')))
        host_name=os.environ.pop('PGHOST');password=os.environ.pop('PGPASSWORD');require(host_name and password)
        STAGE='ACTOR_INVENTORY';channels=WindowsCarryRing(APP);pins=channels.inventory();require(channels.d2_inventory()==pins)
        STAGE='TLS'
        with connect_host(host_name,password) as conn:
            del host_name,password;result=run(conn,channels,pins)
        print(json.dumps(result,sort_keys=True,separators=(',',':')),flush=True);return 0
    except BaseException:
        print('D2_CARRY_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
if __name__=='__main__':sys.exit(launch())
