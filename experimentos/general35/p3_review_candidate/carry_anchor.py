"""Inactive D3 preflight: readonly retrospective D2 verification, prospective
carry FileID/file hash. No dispatch, grants, credentials, CREATE, or journal
recovery. Caller must already hold authenticated GEN2 TLS/advisory lease.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime,timezone
from hashlib import sha256
import os,re,sqlite3,sys
from core import p2_retention_carry_host35 as host,p2_retention_carry_storage35 as storage
from core import p2_retention_carry_journal35 as carry,p2_retention_journal35 as d
from core import p2_retention35 as r,p2_journal35 as j,p2_retention_reconcile35 as rec
from core import p2_retention_inspect35 as inspector,p2_windows_store35 as nt
from core.colony_postgres_broker import Broker
from core.ring9_runtime import ROLES,check_binding,require,digest
from core.ring9_host_readback import HostReadback,OLD_RECEIPT_PIN
from core.p2_coordinator35 import stable_snapshot

D2_RUN=52085302400
D2_CHAIN='2505f5729faf1631e3d7bd8c62854dc7a0650f3dc11c34bc8765452b048e8c77'
D2_RECEIPTS='2910ce50923e685fb34070df9907c16ad86b6f3d19ff0f06e62266b9175499fa'
D2_CARRIED='67b5deff1abd704289b0d5a95876cc02d5fd6b5485d7374693056cdf95fb300e'
CURRENT_PIN='c334aaa516eff14f62fe6a18ec4d9de693dfc7348f6649629646fa40f0909e5e'
CURRENT_RECEIPTS='edfdc0d94d937bf3f09f43cc15ec71d14b9bbcd0477f645993a09a0d5c8ddab8'
COUNTS={'sessions':45,'receipts':267,'messages':26,'acks':26,'memories':45}

from core.g4_ring6_anchor35 import project_pilot2,PILOT2_PIN
from core.p3_review_anchor35 import project_ring6,FINAL

def snapshot_pin(value):
    """Historical D2 check applied only to the exact proven post-PILOT2 projection."""
    value=stable_snapshot(value)
    if digest(value)==FINAL:value=project_ring6(value)
    if digest(value)==PILOT2_PIN:value=project_pilot2(value)
    require({k:len(value[k]) for k in COUNTS}==COUNTS
            and type(value['old_receipt_count']) is int and value['old_receipt_count']==77
            and value['old_receipt_digest']==OLD_RECEIPT_PIN
            and all(s['closed'] is True for s in value['sessions'])
            and len({v['receipt_id'] for v in value['receipts']})==267
            and digest(sorted(value['receipts'],key=lambda v:v['receipt_id']))==CURRENT_RECEIPTS
            and digest(value)==CURRENT_PIN)
    return value

def verify_completed(data,cycle,origin,before,current,opaque,identity):
    """Regrade exact composite D2 against externally pinned PG and chain;
    never use observed file identity as retrospective evidence.
    """
    m,_,state,chain,issues,rows,pending,summary=data
    require(state=='COMPLETE' and chain==D2_CHAIN and pending is False
            and len(rows)==36 and len(issues)==9 and type(summary) is bytes
            and type(m) is dict and m.keys()=={'plan','before','identity','carry'}
            and j.pack(m['plan'])==j.pack(d.plan(cycle))
            and j.pack(m['before'])==j.pack(before)==j.pack(cycle.prior.baseline)
            and j.pack(m['identity'])==j.pack(identity))
    witness=m['carry'];admission=witness['admission']
    require(witness['domain']==carry.DOMAIN
            and admission['status']=='D2_PENDING_READ_EXACT_MATCH'
            and admission['original_chain']==rec.D2_CHAIN
            and admission['file_sha256']==rec.D2_FILE==origin.file_digest
            and admission['file_identity_sha256']==rec.D2_ID==origin.identity_digest
            and admission['pending_receipt_set_sha256']==D2_CARRIED
            and admission['recovery_authorized'] is False
            and type(opaque) is dict and set(opaque)==set(ROLES)
            and witness['opaque']=={role:sorted(opaque[role]) for role in ROLES}
            and sum(map(len,opaque.values()))==4 and sum(bool(x) for x in opaque.values())==2
            and [[j.sha(j.pack(rows[n][0])),j.sha(j.pack(rows[n][1]))] for n in (0,1)]==witness['carried']
            and digest(sorted([rows[n][1]['receipt'] for n in (0,1)],key=lambda q:q['receipt_id']))==D2_CARRIED)
    old=origin.d2_audit[5]
    require(j.pack(rows[0])==j.pack(old[0]) and j.pack(rows[1][0])==j.pack(old[1][0]) and old[1][1] is None)
    found=carry.verify_final(cycle,before,snapshot_pin(current),rows,issues,opaque)
    require(j.pack(found)==summary and found['receipt_set_digest']==D2_RECEIPTS
            and found['status']=='P2_D2_CARRY_COMPOSITE_MATCH'
            and found['carried_receipts']==2 and found['newly_executed_receipts']==34
            and found['global_homologation'] is False and found['plugins_proven'] is False)
    return found

def _legacy_pins(connection,broker,cycle,guard):
    """Independently recover opaque allowlist from GEN1, never from journal."""
    require(guard() is True)
    c=connection;out={};count=0
    with c.transaction():
        c.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        c.execute('SET LOCAL search_path TO pg_catalog, pg_temp')
        c.execute("SET LOCAL TIME ZONE 'UTC'")
        c.execute("SET LOCAL lock_timeout TO '5s'")
        c.execute("SET LOCAL statement_timeout TO '15s'")
        require(c.execute('SHOW transaction_read_only').fetchone()==('on',))
        for role in ROLES:
            actor,prefix=host._scope_space(broker,cycle,role)
            c.execute('SET LOCAL ROLE general35_'+role)
            require(c.execute('SELECT current_user=%s',('general35_'+role,)).fetchone()==(True,))
            hist=c.execute(host.GEN1_ROWS,(actor,prefix)).fetchall()
            out[role]=host._opaque_rows(hist,actor);count+=len(hist)
    require(guard() is True and count==12 and len(out[ROLES[0]])==2
            and sum(map(len,out.values()))==4 and sum(bool(v) for v in out.values())==2)
    return out

@dataclass(frozen=True,repr=False)
class ReadonlyAnchor:
    # Private scoped object, not approval or lease acquisition.
    base:object
    guard:object
    verify_files:object
    new_file_sha256:str
    new_file_identity_sha256:str
    def receipt(self):
        require(self.guard() is True and self.verify_files() is True
                and all(type(v) is str and re.fullmatch("[a-f0-9]{64}",v)
                        for v in (self.new_file_sha256,self.new_file_identity_sha256)))
        return {'status':'D3_CARRY_ANCHOR_READONLY','source_d2_run':D2_RUN,
                'd2_chain_sha256':D2_CHAIN,'d2_receipt_set_sha256':D2_RECEIPTS,
                'd2_carried_receipt_set_sha256':D2_CARRIED,
                'prospective_carry_file_sha256':self.new_file_sha256,
                'prospective_carry_identity_sha256':self.new_file_identity_sha256,
                'snapshot_sha256':CURRENT_PIN,'snapshot_receipts_sha256':CURRENT_RECEIPTS,
                **COUNTS,'historical':77,'carry_anchor_is_prospective':True,
                'native_owner_approval_proven':False,'native_actor_sessions_proven':False,
                'protected_host_attestation_proven':False,
                'dispatch_authorized':False,'writes':0,'provider_calls':0}

@contextmanager
def completed_scope(connection,broker,*,lease):
    """Read-only prospective anchor under same native handles and lease.
    Caller publishes sanitized receipt only after context exits successfully.
    No native D3 authority; no allocation or writes whatsoever.
    """
    try:
        require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and type(broker) is Broker)
        guard=host._lease_guard(connection,lease)
        with host.original_scope() as origin:
            base=origin.base;require(guard() is True and origin.verify_original() is True)
            area=base.directory.parent/storage.AREA;path=area/storage.FILENAME;api=base.api
            with api.hold(area,'DIRECTORY_ACL') as ah,api.hold(path,'FILE_CHANGE') as fh:
                entry=nt._directory(api,ah,base.sid,base.volume,private=True)
                refs=base.refs[:-1]+[(area,entry,{'private':True})]
                require(len({v[1][0] for v in refs})==len(refs)
                        and entry[0]!=base.refs[-1][1][0]
                        and nt.acl._effective_directory_access(area,base.sid) is True)
                sibling=nt.Store(api,base.sid,area,refs,base.token,base.integrity)
                try:
                    def inventory():
                        sibling.check()
                        require(set(os.listdir(area))=={storage.FILENAME})
                        fid=sibling.file(path,'database')
                        require(nt.fs.metadata(api.metadata(fh),directory=False,volume=base.volume)==fid)
                        return fid
                    fid=inventory();ident=(fid,tuple(v[1][0] for v in refs))
                    identity_sha=sha256(j.pack(ident)).hexdigest()
                    file_sha=inspector.file_hash(path,api,fid,base.volume)
                    def files():
                        require(base.active and sibling.active and guard() is True
                                and origin.verify_original() is True and inventory()==fid
                                and inspector.file_hash(path,api,fid,base.volume)==file_sha and inventory()==fid)
                        return True
                    require(files() is True)
                    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,isolation_level=None,timeout=5)
                    try:
                        nt.settings(db,readonly=True)
                        require(nt._runtime(db)==base.runtime)
                        data=host._read_audit(db,d.audit)
                    finally:db.close()
                    require(files() is True)
                    prior_manifest=origin.d2_audit[0];plan=prior_manifest['plan']
                    prior=r._recover(origin.d1_audit,prior_manifest['before'],chain=r.D1_CHAIN,
                                     receipt_set=r.D1_RECEIPTS,observed_at=datetime.now(timezone.utc))
                    cycle=r.Retention(prior,plan['nonce'],plan['sessions'])
                    require(j.pack(d.plan(cycle))==j.pack(plan));check_binding(broker,cycle.ring)
                    reader=HostReadback(connection,broker,cycle.ring)
                    current=snapshot_pin(reader());opaque=_legacy_pins(connection,broker,cycle,guard)
                    verify_completed(data,cycle,origin,prior.baseline,current,opaque,ident)
                    require(j.pack(snapshot_pin(reader()))==j.pack(current) and files() is True)
                    yield ReadonlyAnchor(base,guard,files,file_sha,identity_sha)
                    require(j.pack(snapshot_pin(reader()))==j.pack(current) and files() is True)
                finally:sibling.active=False
    except Exception:
        raise PermissionError('D3_CARRY_ANCHOR_STOP_READ_ONLY') from None
