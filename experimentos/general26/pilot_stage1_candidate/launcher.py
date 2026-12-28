"""Official GitHub protected workflow launcher. Selected files only."""
import hashlib,io,json,os,re,ssl,sys,types,urllib.request,zipfile
PINS={'core/p2_windows_acl35.py': 'c6ad570bc4cb1bd0a0c1346b2015de0d201c9812a1ddc67fdd042148b061f03f', 'core/p2_windows_filesystem35.py': '9cd2da5f0e1bbe9dfe8320fb63f0b715fc16e914e0a3a5cd49e89ab76b03df25', 'core/p2_windows_store35.py': 'a4396afd3ed505c529ecc2d80afa9856218bff9f2c828c7fb09ffa16009730a4', 'general_executor/legacy_receipts26.py': 'c19392cb5bac998b51a93737b502067030e32517372a3ed9b7bb68c0abbf16b7', 'experimentos/general26/pilot_credit_candidate/core/e26_pilot_credit.py': '3ec486c9ccbc13d5a69ffb4340bf0573a99025b432c473d311f63ea33e6791e2', 'experimentos/general26/pilot_stage1_candidate/core/pilot8_authority.py': '18f0efdbaed8ad784d89f9c12987ec12c16a86d1fe07f0989e85a9cc7e0be996', 'experimentos/general26/pilot_stage1_candidate/core/pilot8_history.py': '8377f00b78a5a3913c0adfd970eea255bee3395f3ab0f5a4095d96df6c19445b', 'experimentos/general26/pilot_stage1_candidate/core/pilot8_native.py': 'd75da3868652308520d20704596585022813171bb450fe44215bdf10d89991c5', 'experimentos/general26/pilot_stage1_candidate/core/pilot8_windows_store.py': 'f3d2cafe56063f4ee7989d741a8c6c672eb3ef961fabc465fb1c2814da9eb123', 'experimentos/general26/pilot_stage1_candidate/wires/A07_T2.json': '0a6712f0c4f970725c7f49b6f8615eb864bae1868e011ec1f6e36883d7fba160', 'experimentos/general26/pilot_stage1_candidate/wires/C06_T2.json': '5f089f6629df9a8d452df371c37bee33694f63fa56d374da3ceb9b9b28a6d845', 'experimentos/general26/pilot_stage1_candidate/wires/D04_T2.json': '207076326ce52fea7a3a3f62c7c5faa26b85040ca145b675ba1ef953b9bd6f1e', 'experimentos/general26/pilot_stage1_candidate/wires/E08_T2.json': 'e579e13be4fdd1f819b94decfc327e2f557d0c272ebb3144caf3183149a16f7d', 'experimentos/general26/pilot_stage1_candidate/wires/M05_T2.json': 'b9ab862d6f839acd9901264bfdc0edc81605aaf4603f0c079405e07939421e5a', 'experimentos/general26/pilot_stage1_candidate/wires/P03_T2.json': 'fca6308d19e77364fcf11ef51117d836af4b241d0e27c492f1fc86cadc535786', 'experimentos/general26/pilot_stage1_candidate/wires/R01_T2.json': '2c0539b2d5e33fa75a81fcd410d08a6d2cfc603abf16f34e289d4c0551cc6085', 'experimentos/general26/pilot_stage1_candidate/wires/S02_T2.json': '89e977987ac56ed74966a037243ebade4d9714e057b69df79e2e9bcffccb5e43'}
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
              "GITHUB_WORKFLOW_REF":"edmilsonalmeida-ai/general-comandante/.github/workflows/general26-l4-pilot-t2-lab.yml@refs/heads/main"}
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
      ("general_executor.legacy_receipts26","general_executor/legacy_receipts26.py"),
      ("e26_pilot_credit","experimentos/general26/pilot_credit_candidate/core/e26_pilot_credit.py"),
      ("pilot8_authority",base+"core/pilot8_authority.py"),
      ("pilot8_windows_store",base+"core/pilot8_windows_store.py"),
      ("pilot8_history",base+"core/pilot8_history.py"),
      ("pilot8_native",base+"core/pilot8_native.py")]
    check(all(n not in sys.modules for n in ["core","general_executor"]+[n for n,_ in modules]))
    for name in ("core","general_executor"):
        pkg=types.ModuleType(name);pkg.__path__=[];pkg.__package__=name;sys.modules[name]=pkg
    for name,rel in modules:
        module=types.ModuleType(name);module.__file__=rel;module.__package__=name.rpartition(".")[0]
        sys.modules[name]=module
        parent,_,child=name.rpartition(".")
        if parent:setattr(sys.modules[parent],child,module)
        exec(compile(verified[rel],rel,"exec"),module.__dict__)
    cases=sys.modules["pilot8_authority"].CASES
    bodies=tuple(verified[base+"wires/"+case+"_T2.json"] for case in cases)
    sys.modules["pilot8_native"].run(bodies)

if __name__=="__main__":
    try:main()
    except Exception as e:
        # Exception arguments can contain local paths, provider data or secrets.
        # Emit only known enum from our fail-closed classes; generic otherwise.
        name=type(e).__module__+"."+type(e).__name__
        known={"pilot8_authority.Stop","pilot8_windows_store.StoreStop","core.p2_windows_store35.StoreStop",
               "e26_pilot_credit.Stop","__main__.Halt"}
        code=getattr(e,"code",None) if name.endswith("StoreStop") else (e.args[0] if name in known and len(e.args)==1 else None)
        if type(code) is not str or not re.fullmatch("[A-Z_]{3,60}",code):code="UNVERIFIED_STOP"
        print("E26_T2_STOP "+code+" RECONCILE_READ_ONLY",flush=True)
        raise SystemExit(2)
