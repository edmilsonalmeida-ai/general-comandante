"""One protected read-only D3 prerequisite; no broker dispatch or allocation."""
import json,os,re,sys
from core import p2_d3_carry_anchor35 as anchor
from core.ring9_host_readback import LOCK_QUERY
from core.ring9_runtime import require
from scripts.general35_retention_lab import EXPECTED,SESSION_IDENTITY,lease_callback
from scripts.general35_ring9_windows import binding,APP
from scripts.general35_retention_carry_windows import WindowsCarryRing
from scripts.general35_session_lab import connect_host,exclusive

WORKFLOW_REF='edmilsonalmeida-ai/general-comandante/.github/workflows/general35-p2-d3-carry-anchor-lab.yml@refs/heads/main'
STAGE='ENVIRONMENT'

def deny_broker_connection():
    """HostReadback uses the acquired connection; broker effects stay disabled."""
    raise PermissionError('D3_READONLY_NO_BROKER_EFFECT')

def validate_receipt(result):
    fixed={'status':'D3_CARRY_ANCHOR_READONLY','source_d2_run':anchor.D2_RUN,
           'd2_chain_sha256':anchor.D2_CHAIN,'d2_receipt_set_sha256':anchor.D2_RECEIPTS,
           'd2_carried_receipt_set_sha256':anchor.D2_CARRIED,
           'snapshot_sha256':anchor.CURRENT_PIN,'snapshot_receipts_sha256':anchor.CURRENT_RECEIPTS,
           **anchor.COUNTS,'historical':77,'carry_anchor_is_prospective':True,
           'native_owner_approval_proven':False,'native_actor_sessions_proven':False,
           'protected_host_attestation_proven':False,'dispatch_authorized':False,'writes':0,'provider_calls':0}
    hashes=('prospective_carry_file_sha256','prospective_carry_identity_sha256')
    require(type(result) is dict and result.keys()==set(fixed)|set(hashes)
            and all(type(result[k]) is type(v) and result[k]==v for k,v in fixed.items())
            and all(type(result[k]) is str and re.fullmatch('[0-9a-f]{64}',result[k]) for k in hashes))
    return dict(result)

def run(conn,channels,pins):
    global STAGE
    STAGE='LEASE';exclusive(conn)
    row=conn.execute(SESSION_IDENTITY).fetchone()
    require(type(row) is tuple and len(row)==2 and type(row[0]) is int and row[0]>0 and row[1] is True)
    lease=lease_callback(conn,row[0]);require(lease() is True)
    STAGE='BINDING';broker,ring=binding(pins,deny_broker_connection);channels.ring=ring
    STAGE='CARRY_ANCHOR'
    with anchor.completed_scope(conn,broker,lease=lease) as proof:
        STAGE='ACTOR_RECHECK'
        require(channels.d2_inventory()==pins and lease() is True and proof.verify_files() is True)
        STAGE='CARRY_ANCHOR_RECHECK';summary=validate_receipt(proof.receipt())
    STAGE='LEASE_RELEASE'
    require(lease() is True and conn.execute('SELECT pg_advisory_unlock(350026,350035)').fetchone()==(True,))
    require(conn.execute(LOCK_QUERY).fetchone()==(False,))
    # No output here. Caller closes the authenticated connection first.
    return {**summary,'signer_inventory_rechecked':9,'lease_released':True,
            'paid_usd':0,'operational_go':False}

def launch():
    global STAGE
    STAGE='ENVIRONMENT'
    try:
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode
                and all(os.environ.get(k)==v for k,v in EXPECTED.items()) and os.environ.get('RUNNER_DEBUG')!='1')
        sha=os.environ.get('GITHUB_SHA','');runid=os.environ.get('GITHUB_RUN_ID','')
        require(re.fullmatch('[0-9a-f]{40}',sha) and re.fullmatch('[1-9][0-9]{0,19}',runid)
                and os.environ.get('GITHUB_WORKFLOW_SHA')==sha
                and os.environ.get('GITHUB_WORKFLOW_REF')==WORKFLOW_REF
                and os.environ.get('GITHUB_TRIGGERING_ACTOR')=='edmilsonalmeida-ai')
        host=os.environ.pop('PGHOST');pw=os.environ.pop('PGPASSWORD');require(host and pw)
        STAGE='ACTOR_INVENTORY';channels=WindowsCarryRing(APP);pins=channels.inventory()
        require(channels.d2_inventory()==pins)
        STAGE='TLS'
        with connect_host(host,pw) as conn:
            del host,pw
            result=run(conn,channels,pins)
        STAGE='OUTPUT'
        print(json.dumps(result,sort_keys=True,separators=(',',':')),flush=True);return 0
    except BaseException:
        print('D3_CARRY_ANCHOR_STOP '+STAGE+' RECONCILE_READ_ONLY',flush=True);return 1
if __name__=='__main__':sys.exit(launch())
