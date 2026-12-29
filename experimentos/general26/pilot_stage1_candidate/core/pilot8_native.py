"""Stage1 only. No import-time I/O, no retry, no general project changes."""
from datetime import datetime,timezone
from pathlib import Path
import json,os,re,ssl,sys,urllib.request,secrets
from functools import partial
import pilot8_authority as auth
from pilot8_windows_store import parent_scope,pilot_storage,pilot_connection,pilot_tx,NAME
from pilot8_history import history_guard
import e26_pilot_credit as credit
from core import p2_windows_store35 as old
DIGESTS=("2c0539b2d5e33fa75a81fcd410d08a6d2cfc603abf16f34e289d4c0551cc6085",
"89e977987ac56ed74966a037243ebade4d9714e057b69df79e2e9bcffccb5e43",
"fca6308d19e77364fcf11ef51117d836af4b241d0e27c492f1fc86cadc535786",
"207076326ce52fea7a3a3f62c7c5faa26b85040ca145b675ba1ef953b9bd6f1e",
"b9ab862d6f839acd9901264bfdc0edc81605aaf4603f0c079405e07939421e5a",
"5f089f6629df9a8d452df371c37bee33694f63fa56d374da3ceb9b9b28a6d845",
"0a6712f0c4f970725c7f49b6f8615eb864bae1868e011ec1f6e36883d7fba160",
"e579e13be4fdd1f819b94decfc327e2f557d0c272ebb3144caf3183149a16f7d")
REF="edmilsonalmeida-ai/general-comandante/.github/workflows/general26-l4-pilot-t2-lab.yml@refs/heads/main"
POST="https://api.deepseek.com/chat/completions"
req=auth.req
def report(marker,obj):
    print(marker+' '+json.dumps(obj,ensure_ascii=True,sort_keys=True,separators=(",",":")),flush=True)
def date_gate():
    req(datetime.now(timezone.utc).strftime("%Y-%m-%d")=="2026-12-29","TARIFF_WINDOW_EXPIRED")
def direct_post(key,body):
    date_gate()
    req(not any(os.environ.get(v) for v in ("SSL_CERT_FILE","SSL_CERT_DIR","SSLKEYLOGFILE")),"TLS_REFUSED")
    ctx=ssl.create_default_context(); req(ctx.check_hostname and ctx.verify_mode==ssl.CERT_REQUIRED,"TLS_REFUSED")
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),credit.NoRedirect(),urllib.request.HTTPSHandler(context=ctx))
    request=urllib.request.Request(POST,data=body,method="POST",headers={"Authorization":"Bearer "+key,"Accept":"application/json","Content-Type":"application/json"})
    with opener.open(request,timeout=60) as response:
        req(response.status==200 and response.geturl()==POST,"HTTP_REFUSED")
        req(response.headers.get_content_type()=="application/json","CONTENT_TYPE")
        return response.read(262145)
def run(bodies):
    req(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site,"PLATFORM")
    expected=dict(credit.FIXED);expected["GITHUB_WORKFLOW_REF"]=REF
    req(all(os.environ.get(k)==v for k,v in expected.items()) and os.environ.get("RUNNER_DEBUG")!="1","CONTEXT_REFUSED")
    runid=os.environ.get("GITHUB_RUN_ID","");sha=os.environ.get("GITHUB_SHA","")
    req(re.fullmatch("[1-9][0-9]{0,19}",runid) and re.fullmatch("[a-f0-9]{40}",sha)
        and os.environ.get("GITHUB_WORKFLOW_SHA")==sha,"RUN_REFUSED")
    date_gate()
    req(type(bodies) is tuple and len(bodies)==8,"BODY_NOT_APPROVED")
    for case,body,pin in zip(auth.CASES,bodies,DIGESTS):
        req(auth.sha(body)==pin,"BODY_NOT_APPROVED");auth.inspect_wire_body(body,case)
    local_paths=credit.components(os.environ);native=credit.known_current_profile()
    req(tuple(credit.ntpath.normcase(v) for v in native)==tuple(credit.ntpath.normcase(os.environ[k]) for k in ("USERPROFILE","LOCALAPPDATA")),"PROFILE")
    before=credit.metadata(local_paths,os.lstat,sys.version_info[:2])
    approval=auth.sha(json.dumps(["E26-PILOT-8","8119507933","8119647651","8119803975",runid,sha,DIGESTS],separators=(",",":")).encode())
    # Historical ledger is held in a read transaction for the entire pilot.
    with parent_scope() as host,history_guard(host) as (baseline,historical_check):
        req(baseline==957,"BASE_CHANGED")
        req(before==credit.metadata(local_paths,os.lstat,sys.version_info[:2]),"CREDENTIAL_CHANGED")
        # One private new folder never reuses an existing pilot, even an empty one.
        with pilot_storage(create=True) as store:
            ident=store.allocate_once()
            with pilot_connection(store,ident,readonly=False) as db:
                salt=secrets.token_bytes(32)
                anchor=old._anchor(store,ident,store.runtime,runid,sha,salt)
                a=auth.Authority(db,partial(pilot_tx,store,db,ident),run=runid,approval=approval,
                    body_digests=DIGESTS,baseline=baseline,anchor=anchor,salt=salt)
                a.initialize_once()
                # Confirm persisted readback before unlocking credential or POST.
                req(a.verify()==(0,957,False),"LEDGER_INIT")
                report("E26_T2_ADMISSION",dict(run_id=runid,source_sha=sha,anchor_sha256=anchor,approval_sha256=approval,
                     baseline_estimated_micro_usd=baseline,cap_micro_usd=auth.CAP,reserve_each_micro_usd=auth.RESERVE,
                     private_acl_verified=True,sqlite_runtime_verified=True,provider_calls=0))
                key=credit.protected_key(Path(local_paths[-1]),before[-1])
                try:
                    req(before==credit.metadata(local_paths,os.lstat,sys.version_info[:2]),"CREDENTIAL_CHANGED")
                    def guard():
                        date_gate();historical_check();store.verify(NAME,ident)
                        req(before==credit.metadata(local_paths,os.lstat,sys.version_info[:2]),"CREDENTIAL_CHANGED")
                    def balance():
                        guard();return credit.classify(credit.direct_get(key))
                    def post(body):
                        guard();return direct_post(key,body)
                    count,exposure,pending=auth.stage1(a,bodies,balance,post,report)
                    req((count,pending)==(8,False),"RECEIPTS_INCOMPLETE")
                finally:del key
            # Reopen read-only to verify the exact durable receipt ledger.
            with pilot_connection(store,ident,readonly=True) as db:
                ro=auth.Authority(db,None,run=runid,approval=approval,body_digests=DIGESTS,baseline=baseline,anchor=anchor,salt=salt)
                req(ro.verify()==(count,exposure,False),"READBACK_MISMATCH")
                historical_check()
                report("E26_T2_DURABLE_READBACK",dict(run_id=runid,source_sha=sha,anchor_sha256=anchor,
                    receipt_count=count,estimated_pilot_micro_usd=exposure-baseline,estimated_combined_micro_usd=exposure,
                    pending=0,read_only_reopen=True,paid_calls=count,provider_billing_reconciled=False,
                    semantic_learning_proven=False,global_homologation=False,operational_go=False))
