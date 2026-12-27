"""Official GitHub protected workflow launcher. Selected files only."""
import hashlib,io,json,os,re,ssl,sys,types,urllib.request,zipfile
PINS={"core/p2_windows_acl35.py":"c6ad570bc4cb1bd0a0c1346b2015de0d201c9812a1ddc67fdd042148b061f03f","core/p2_windows_filesystem35.py":"9cd2da5f0e1bbe9dfe8320fb63f0b715fc16e914e0a3a5cd49e89ab76b03df25","core/p2_windows_store35.py":"a4396afd3ed505c529ecc2d80afa9856218bff9f2c828c7fb09ffa16009730a4","experimentos/general26/pilot_stage1_candidate/core/pilot8_windows_store.py":"f3d2cafe56063f4ee7989d741a8c6c672eb3ef961fabc465fb1c2814da9eb123","experimentos/general26/cache_acl_eligibility/core/e26_acl_eligibility.py":"4210192cd9de21de8fb8f83f2c02a1217f9e517b73481413aa7912ff1b489cc3"}
class Halt(Exception):pass
def check(ok):
    if not ok:raise Halt("LAUNCH_REFUSED")
class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def main():
    check(sys.platform=="win32" and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
    expected={"GITHUB_ACTIONS":"true","GITHUB_REPOSITORY":"edmilsonalmeida-ai/general-comandante",
              "GITHUB_REPOSITORY_ID":"1389293938","GITHUB_REPOSITORY_OWNER":"edmilsonalmeida-ai",
              "GITHUB_ACTOR":"edmilsonalmeida-ai","GITHUB_ACTOR_ID":"334182461","GITHUB_TRIGGERING_ACTOR":"edmilsonalmeida-ai",
              "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main","GITHUB_RUN_ATTEMPT":"1",
              "RUNNER_NAME":"GENERAL-LAB-WINDOWS","RUNNER_OS":"Windows",
              "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/.github/workflows/general26-cache-acl-eligibility-readonly-lab.yml@refs/heads/main"}
    check(all(os.environ.get(k)==v for k,v in expected.items()) and os.environ.get("RUNNER_DEBUG")!="1")
    sha=os.environ.get("GITHUB_SHA","");runid=os.environ.get("GITHUB_RUN_ID","")
    check(re.fullmatch("[a-f0-9]{40}",sha) and re.fullmatch("[1-9][0-9]{0,19}",runid) and os.environ.get("GITHUB_WORKFLOW_SHA")==sha)
    check(not any(os.environ.get(v) for v in ("SSL_CERT_FILE","SSL_CERT_DIR","SSLKEYLOGFILE")))
    tls=ssl.create_default_context();check(tls.check_hostname and tls.verify_mode==ssl.CERT_REQUIRED)
    url="https://codeload.github.com/edmilsonalmeida-ai/general-comandante/zip/"+sha
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),Direct(),urllib.request.HTTPSHandler(context=tls))
    with opener.open(url,timeout=35) as response:
        check(response.status==200 and response.geturl()==url);raw=response.read(33554433)
    check(0<len(raw)<=33554432)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist();check(len(infos)<10000)
        names=[i.filename for i in infos];check(len(names)==len(set(names)))
        prefix="general-comandante-"+sha+"/"
        verified={}
        for rel,pin in PINS.items():
            info=z.getinfo(prefix+rel);check(0<info.file_size<=131072)
            data=z.read(info);check(hashlib.sha256(data).hexdigest()==pin)
            verified[rel]=data
    # No executable material is written to the host's default TEMP DACL.
    # Create isolated module names exclusively from exact pinned bytes in memory.
    base="experimentos/general26/pilot_stage1_candidate/"
    modules=[
      ("core.p2_windows_acl35","core/p2_windows_acl35.py"),
      ("core.p2_windows_filesystem35","core/p2_windows_filesystem35.py"),
      ("core.p2_windows_store35","core/p2_windows_store35.py"),
      ("pilot8_windows_store",base+"core/pilot8_windows_store.py"),
      ("e26_acl_eligibility","experimentos/general26/cache_acl_eligibility/core/e26_acl_eligibility.py")]
    check(all(n not in sys.modules for n in ["core"]+[n for n,_ in modules]))
    for name in ("core",):
        pkg=types.ModuleType(name);pkg.__path__=[];pkg.__package__=name;sys.modules[name]=pkg
    for name,rel in modules:
        module=types.ModuleType(name);module.__file__=rel;module.__package__=name.rpartition(".")[0]
        sys.modules[name]=module
        parent,_,child=name.rpartition(".")
        if parent:setattr(sys.modules[parent],child,module)
        exec(compile(verified[rel],rel,"exec"),module.__dict__)
    probe=sys.modules["e26_acl_eligibility"]
    r=probe.run(); default=probe.flags()
    check(type(r) is dict and set(r)==set(default)|{"status","reason"})
    for k,v in default.items():
        if k=="root_fileid_digest":
            check((type(r[k]) is str and re.fullmatch("[a-f0-9]{64}",r[k])) if r["root_native_verified"] else r[k] is None)
        else:check(type(r[k]) is type(v))
    check(r["writes"]==r["provider_calls"]==0 and all(r[k] is False for k in ("credential_accessed","ledger_read","scheduled_task_verified","repair_authorized")))
    check(r["status"] in {"ACL_SHAPE_ELIGIBLE_OWNER_REVIEW","ACL_SHAPE_NOT_ELIGIBLE","ACL_ELIGIBILITY_STOP"} and r["reason"] in probe.REASONS)
    if r["status"]=="ACL_SHAPE_ELIGIBLE_OWNER_REVIEW":
        check(r["reason"]=="NONE" and all(r[k] is True for k in ("runner_token_verified","root_native_verified","owner_trusted","dacl_supported","ace_types_known","all_flags_zero","exact_one_offender","proposed_subset","eligible_for_owner_review")))
    else:check(r["reason"]!="NONE" and r["eligible_for_owner_review"] is False)
    if r["status"]=="ACL_ELIGIBILITY_STOP":check(all(r[k]==v for k,v in default.items()))
    print("E26_CACHE_ACL_ELIGIBILITY_READ_ONLY "+json.dumps({**r,"source_sha":sha,"run_id":runid},sort_keys=True,separators=(",",":")),flush=True)
    if r["status"]!="ACL_SHAPE_ELIGIBLE_OWNER_REVIEW":raise Halt("ACL_ELIGIBILITY_STOP")

if __name__=="__main__":
    try:main()
    except Exception as e:
        # Exception arguments can contain local paths, provider data or secrets.
        # Emit only known enum from our fail-closed classes; generic otherwise.
        name=type(e).__module__+"."+type(e).__name__
        known={"pilot8_windows_store.StoreStop","core.p2_windows_store35.StoreStop",
               "__main__.Halt"}
        code=getattr(e,"code",None) if name.endswith("StoreStop") else (e.args[0] if name in known and len(e.args)==1 else None)
        if type(code) is not str or not re.fullmatch("[A-Z_]{3,60}",code):code="UNVERIFIED_STOP"
        print("E26_CACHE_ACL_ELIGIBILITY_READ_ONLY_STOP "+code+" RECONCILE_READ_ONLY",flush=True)
        raise SystemExit(2)
