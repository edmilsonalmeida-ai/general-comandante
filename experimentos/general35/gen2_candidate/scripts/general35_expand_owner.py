"""Inactive trusted owner transition, no connection creation, CLI, grant/DDL or retry.
Require an independently authenticated private snapshot and 9 possession proofs.
"""
import re
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from time import monotonic
from scripts import general35_pair_review as review
from scripts import general35_expand_plan as expansion
from scripts import general35_pair_owner as first

PAIR_PIN="9217a641b47da18843a0aad72e3cfcdee944baf8af32a757c56c9bcc65dea5a6"
BUNDLE_PIN="fdf1a5c53c59e1d430bb14f9fbf24f9390708e3f6d85697e167f173de3f85c53"
INVENTORY_PIN="e14b9668f8888f12e28020df6febfa0179a28ac50b154b03e78843173b9bc125"
COUNTS={"identity":2,"epoch":1,"member":2,"session":13,"message":4,"ack":4,"memory":12,"receipt":77,"quarantine":0}
HEX=re.compile("[a-f0-9]{64}")
# All roles must already be configured. This candidate never creates roles or grants.
ROLE_GUARD="""
SELECT (SELECT count(*)=10 FROM pg_roles WHERE rolname IN
  ('general35_general','general35_micelio','general35_forrageiras','general35_engenharia',
   'general35_ciencias','general35_operacoes','general35_governanca','general35_vigia',
   'general35_conselho','general35_broker') AND
  NOT (rolcanlogin OR rolsuper OR rolbypassrls OR rolinherit OR rolcreaterole OR rolcreatedb OR rolreplication)
  AND pg_has_role('general35_host',oid,'SET'))
"""
# Canonical catalog snapshot of the code and complete relevant grant graph.
# Operator independently reviews the function/trigger definitions and ACLs and
# pins this digest before rotation. No password-bearing catalog fields read.
SCHEMA_SQL = """
WITH ns AS (SELECT oid,nspname,nspowner,nspacl FROM pg_namespace WHERE nspname='general_colony35'),
  relations AS (SELECT c.* FROM pg_class c JOIN ns ON ns.oid=c.relnamespace),
  functions AS (SELECT p.* FROM pg_proc p JOIN ns ON ns.oid=p.pronamespace)
SELECT jsonb_build_object(
 'schema',(SELECT jsonb_build_array(nspname,pg_get_userbyid(nspowner),nspacl::text) FROM ns),
 'database',(SELECT jsonb_build_array(datname,pg_get_userbyid(datdba),datacl::text) FROM pg_database WHERE datname=current_database()),
 'roles',(SELECT coalesce(jsonb_agg(jsonb_build_array(rolname,rolsuper,rolinherit,rolcreaterole,rolcreatedb,rolcanlogin,rolreplication,rolbypassrls) ORDER BY rolname COLLATE "C"),'[]'::jsonb) FROM pg_roles),
 'membership',(SELECT coalesce(jsonb_agg(jsonb_build_array(r.rolname,m.rolname,g.rolname,a.admin_option,a.inherit_option,a.set_option)
                   ORDER BY r.rolname COLLATE "C",m.rolname COLLATE "C",g.rolname COLLATE "C"),'[]'::jsonb)
       FROM pg_auth_members a JOIN pg_roles r ON r.oid=a.roleid JOIN pg_roles m ON m.oid=a.member JOIN pg_roles g ON g.oid=a.grantor),
 'relations',(SELECT coalesce(jsonb_agg(jsonb_build_array(relname,relkind,pg_get_userbyid(relowner),relacl::text,relrowsecurity,relforcerowsecurity)
               ORDER BY relname COLLATE "C"),'[]'::jsonb) FROM relations),
 'column_acl',(SELECT coalesce(jsonb_agg(jsonb_build_array(c.relname,a.attnum,a.attname,a.attacl::text)
                  ORDER BY c.relname COLLATE "C",a.attnum),'[]'::jsonb)
             FROM pg_attribute a JOIN relations c ON c.oid=a.attrelid WHERE a.attnum>0 AND NOT a.attisdropped),
 'column_definition',(SELECT coalesce(jsonb_agg(jsonb_build_array(c.relname,a.attnum,a.attname,a.atttypmod,
                    format_type(a.atttypid,a.atttypmod),tn.nspname,t.typname,a.attnotnull,a.atthasdef,
                    a.attidentity,a.attgenerated,a.attndims,a.attstorage,a.attcompression,
                    cn.nspname,co.collname,pg_get_expr(d.adbin,d.adrelid,false))
                    ORDER BY c.relname COLLATE "C",a.attnum),'[]'::jsonb)
             FROM pg_attribute a JOIN relations c ON c.oid=a.attrelid
             JOIN pg_type t ON t.oid=a.atttypid JOIN pg_namespace tn ON tn.oid=t.typnamespace
             LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
             LEFT JOIN pg_collation co ON co.oid=a.attcollation LEFT JOIN pg_namespace cn ON cn.oid=co.collnamespace
             WHERE c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped),
 'constraints',(SELECT coalesce(jsonb_agg(jsonb_build_array(r.relname,k.conname,k.contype,k.condeferrable,k.condeferred,k.convalidated,
                   k.conislocal,k.coninhcount,k.connoinherit,k.conkey,k.confkey,fn.nspname,f.relname,
                   pg_get_constraintdef(k.oid,false)) ORDER BY r.relname COLLATE "C",k.conname COLLATE "C"),'[]'::jsonb)
             FROM pg_constraint k JOIN relations r ON r.oid=k.conrelid
             LEFT JOIN pg_class f ON f.oid=k.confrelid LEFT JOIN pg_namespace fn ON fn.oid=f.relnamespace),
 'indexes',(SELECT coalesce(jsonb_agg(jsonb_build_array(t.relname,i.relname,pg_get_indexdef(x.indexrelid),
                  x.indisvalid,x.indisready,x.indislive,x.indisunique,x.indisprimary,x.indisexclusion,
                  x.indimmediate,x.indnullsnotdistinct,x.indisclustered,x.indisreplident)
                  ORDER BY t.relname COLLATE "C",i.relname COLLATE "C"),'[]'::jsonb)
             FROM pg_index x JOIN relations t ON t.oid=x.indrelid JOIN pg_class i ON i.oid=x.indexrelid),
 'policies',(SELECT coalesce(jsonb_agg(jsonb_build_array(tablename,policyname,permissive,roles,cmd,qual,with_check)
                ORDER BY tablename COLLATE "C",policyname COLLATE "C"),'[]'::jsonb)
            FROM pg_policies WHERE schemaname='general_colony35'),
 'functions',(SELECT coalesce(jsonb_agg(jsonb_build_array(proname,pg_get_function_identity_arguments(oid),pg_get_userbyid(proowner),proacl::text,prosecdef,proconfig,pg_get_functiondef(oid))
                ORDER BY proname COLLATE "C",pg_get_function_identity_arguments(oid) COLLATE "C"),'[]'::jsonb)
              FROM functions WHERE prokind IN ('f','p','w')),
 'triggers',(SELECT coalesce(jsonb_agg(jsonb_build_array(c.relname,t.tgname,t.tgenabled,t.tgisinternal,pg_get_triggerdef(t.oid,false),pg_get_functiondef(t.tgfoid))
                  ORDER BY c.relname COLLATE "C",t.tgname COLLATE "C"),'[]'::jsonb)
             FROM pg_trigger t JOIN relations c ON c.oid=t.tgrelid WHERE NOT t.tgisinternal),
 'default_acl',(SELECT coalesce(jsonb_agg(jsonb_build_array(pg_get_userbyid(d.defaclrole),coalesce(n.nspname,''),d.defaclobjtype,d.defaclacl::text)
                    ORDER BY pg_get_userbyid(d.defaclrole) COLLATE "C",coalesce(n.nspname,'') COLLATE "C",d.defaclobjtype),'[]'::jsonb)
            FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace WHERE d.defaclnamespace=0 OR n.nspname='general_colony35')
 )
"""
SCHEMA_FIELDS={"schema","database","roles","membership","relations","column_acl","column_definition","constraints","indexes","policies","functions","triggers","default_acl"}

def schema_fingerprint(conn):
    """Private catalog digest, not a substitute for an independent review/pin."""
    state=conn.execute(SCHEMA_SQL).fetchone()[0]
    require(type(state) is dict and state.keys()==SCHEMA_FIELDS and
            all(type(v) is list for v in state.values()) and
            state["schema"] and state["database"] and state["functions"] and state["triggers"] and state["column_definition"] and state["constraints"] and state["indexes"])
    return review.digest(state)

# Snapshot only existing gen1 data; new rows checked independently in full state.
# Each digest uses exact PostgreSQL JSONB row text ordered by row hash. Receipt
# digest uses the installed rotation trigger's receipt_id ordering verbatim.
TABLES={
 "identity":("identity","principal IN ('general35_general','general35_micelio')","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "epoch":("broker_epoch","generation=1","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "member":("broker_member","generation=1","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "session":("session","TRUE","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "message":("message","TRUE","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "ack":("ack","TRUE","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "memory":("memory","TRUE","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
 "receipt":("broker_receipt","generation=1","t.receipt_id"),
 "quarantine":("revocation_quarantine","TRUE","encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex')"),
}
def _snapshot_sql():
    fields=[]
    for name,(table,condition,order) in TABLES.items():
        fields.append(f"""'{name}',(SELECT jsonb_build_array(count(*),
          encode(sha256(convert_to(coalesce(string_agg(
             encode(sha256(convert_to(to_jsonb(t)::text,'UTF8')),'hex'),'' ORDER BY {order}),''),'UTF8')),'hex'))
          FROM general_colony35.{table} t WHERE {condition})""")
    return "SELECT jsonb_build_object("+",".join(fields)+")"
SNAPSHOT_SQL=_snapshot_sql()
STATE_SQL="""
SELECT jsonb_build_object(
 'identities', (SELECT coalesce(jsonb_agg(jsonb_build_array(agent_id,authority,principal) ORDER BY agent_id COLLATE "C"),'[]'::jsonb) FROM general_colony35.identity),
 'epochs',(SELECT coalesce(jsonb_agg(jsonb_build_array(generation,epoch,seal) ORDER BY generation),'[]'::jsonb) FROM general_colony35.broker_epoch),
 'members',(SELECT coalesce(jsonb_agg(jsonb_build_array(agent_id,principal,generation,revoked_at) ORDER BY generation,agent_id COLLATE "C"),'[]'::jsonb) FROM general_colony35.broker_member),
 'rotation',(SELECT coalesce(jsonb_agg(jsonb_build_array(generation,next_generation,receipt_count,receipt_digest) ORDER BY generation),'[]'::jsonb) FROM general_colony35.rotation_receipt_seal),
 'open_sessions',(SELECT count(*) FROM general_colony35.session WHERE closed_at IS NULL),
 'unacked',(SELECT count(*) FROM general_colony35.message m WHERE NOT EXISTS(SELECT FROM general_colony35.ack a WHERE a.message_id=m.message_id)),
 'other_receipts',(SELECT count(*) FROM general_colony35.broker_receipt WHERE generation<>1),
 'other_sessions',(SELECT count(*) FROM general_colony35.session WHERE broker_generation IS DISTINCT FROM 1)
)
"""
def require(v):
    if not v:raise PermissionError("rotation_stop_reconcile")
def _setup(conn,*,readonly,schema_pin):
    # READ COMMITTED required by installed rotation guard, before any SELECT.
    conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
    if readonly:conn.execute("SET TRANSACTION READ ONLY")
    conn.execute("SET LOCAL search_path TO pg_catalog, pg_temp")
    conn.execute("SET LOCAL lock_timeout TO '3s'")
    conn.execute("SET LOCAL statement_timeout TO '10s'")
    conn.execute("SET LOCAL TIME ZONE 'UTC'")
    require(conn.execute("SELECT current_setting('server_version_num')::integer >= 160000").fetchone()==(True,))
    require(conn.execute("""SELECT current_database()='general_lab' AND
      current_user=session_user AND EXISTS(
          SELECT FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
          WHERE n.nspname='general_colony35' AND r.rolname=current_user
          AND (r.rolsuper OR r.rolbypassrls))""").fetchone()==(True,))
    _guards(conn,schema_pin)
def _guards(conn,schema_pin):
    require(conn.execute(first.GUARD).fetchone()==(True,) and conn.execute(ROLE_GUARD).fetchone()==(True,))
    require(type(schema_pin) is str and HEX.fullmatch(schema_pin)
            and compare_digest(schema_fingerprint(conn),schema_pin))
def _idle(owner):
    require(owner.autocommit is True and owner.info.transaction_status.name=="IDLE")
def _snapshot(conn,pin):
    value=conn.execute(SNAPSHOT_SQL).fetchone()[0]
    require(type(value) is dict and value.keys()==COUNTS.keys())
    for k,r in value.items():
        require(type(r) is list and len(r)==2 and type(r[0]) is int and r[0]==COUNTS[k]
                and type(r[1]) is str and HEX.fullmatch(r[1]))
    require(type(pin) is str and HEX.fullmatch(pin) and compare_digest(review.digest(value),pin))
    return value
def _expected_state(old,new,phase,receipt_digest):
    identities=old["principals"] if phase==1 else new["principals"]
    result={"identities":[[a,"postgres-role",r[0]] for a,r in sorted(identities.items())],
            "epochs":[[1,review.EPOCH,old["seal"]]],
            "members":[[a,r[0],1,None] for a,r in sorted(old["principals"].items())],
            "rotation":[],"open_sessions":0,"unacked":0,"other_receipts":0,"other_sessions":0}
    if phase==2:
        result["epochs"].append([2,new["epoch"],new["seal"]])
        result["members"] += [[a,r[0],2,None] for a,r in sorted(new["principals"].items())]
        result["rotation"]=[[1,2,77,receipt_digest]]
    return result
def _state(conn,old,new,phase,snapshot):
    result=conn.execute(STATE_SQL).fetchone()[0]
    require(result==_expected_state(old,new,phase,snapshot["receipt"][1]))
def _plan(read_private,epoch,proposal_pin,inventory):
    require(type(epoch) is str and HEX.fullmatch(epoch) and epoch!=review.EPOCH)
    require(type(proposal_pin) is str and HEX.fullmatch(proposal_pin))
    require(sha256(Path(inventory).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==INVENTORY_PIN)
    pins,users=read_private()
    require(set(pins)==set(users)==set(expansion.ALL))
    oldpins={r:pins[r] for r in review.ACCOUNTS};oldusers={r:users[r] for r in review.ACCOUNTS}
    newpins={r:pins[r] for r in expansion.ROLES};newusers={r:users[r] for r in expansion.ROLES}
    approved=dict(old_pin=PAIR_PIN,new_bundle=BUNDLE_PIN,epoch=epoch,prior_epochs=frozenset({review.EPOCH}),inventory=inventory)
    old=review.plan(oldpins,oldusers)
    new=expansion.next_plan(oldpins,oldusers,newpins,newusers,**approved)
    require(compare_digest(review.digest([expansion.DOMAIN,new]),proposal_pin))
    return old,new,(oldpins,oldusers,newpins,newusers),approved
def inspect_transition(owner,*,read_private,epoch,proposal_pin,snapshot_pin,schema_pin,inventory):
    """Read-only after an uncertain commit; no replay. Requires exact gen2 state."""
    _idle(owner)
    old,new,_,_=_plan(read_private,epoch,proposal_pin,inventory)
    with owner.transaction():
        _setup(owner,readonly=True,schema_pin=schema_pin)
        snapshot=_snapshot(owner,snapshot_pin)
        _state(owner,old,new,2,snapshot)
    return {"generation":2,"members_verified":9,"old_receipts_preserved":77,"new_sessions_proven":False}
def rotate(owner,*,read_private,invoke_private,epoch,proposal_pin,snapshot_pin,schema_pin,inventory,confirmed=False):
    """Approved owner only. Failure/uncertain commit => inspect_transition, never retry."""
    require(confirmed is True)
    _idle(owner)
    old,new,parts,approved=_plan(read_private,epoch,proposal_pin,inventory)
    with owner.transaction():
        _setup(owner,readonly=True,schema_pin=schema_pin)
        snapshot=_snapshot(owner,snapshot_pin)
        _state(owner,old,new,1,snapshot)
    started=monotonic()
    proof=expansion.verify_possession(*parts,new,proposal_pin,invoke_private,read_private,**approved)
    require(type(proof) is str and HEX.fullmatch(proof))
    with owner.transaction():
        _setup(owner,readonly=False,schema_pin=schema_pin)
        owner.execute("SELECT pg_advisory_xact_lock(350026,350035)")
        owner.execute(first.LOCK)
        _guards(owner,schema_pin)
        require(monotonic()-started<110)
        require(_plan(read_private,epoch,proposal_pin,inventory)[:2]==(old,new))
        locked=_snapshot(owner,snapshot_pin);require(locked==snapshot)
        _state(owner,old,new,1,locked)
        owner.execute("INSERT INTO general_colony35.broker_epoch(generation,epoch,seal) VALUES (2,%s,%s)",(new["epoch"],new["seal"]))
        for actor,row in sorted(new["principals"].items()):
            if actor not in old["principals"]:
                owner.execute("INSERT INTO general_colony35.identity(agent_id,authority,principal) VALUES (%s,'postgres-role',%s)",(actor,row[0]))
            owner.execute("INSERT INTO general_colony35.broker_member(generation,agent_id,principal) VALUES (2,%s,%s)",(actor,row[0]))
        require(_snapshot(owner,snapshot_pin)==snapshot)
        _state(owner,old,new,2,snapshot)
        _guards(owner,schema_pin)
        require(monotonic()-started<120)
    return inspect_transition(owner,read_private=read_private,epoch=epoch,proposal_pin=proposal_pin,
                              snapshot_pin=snapshot_pin,schema_pin=schema_pin,inventory=inventory)
