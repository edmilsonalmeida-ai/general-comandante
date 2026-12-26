"""Manual LAB public-only artifact handoff. No DB access or provider calls."""
import hashlib,json,os,re,sys,subprocess,time
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
TASK="GENERAL26-WINDOWS-CLOUD-CHECKPOINT-V1"
PAYLOAD={"operation":"sha256-recovery","input":"synthetic-general26-checkpoint-v1"}
def check(ok):
    if not ok: raise ValueError("handoff_denied")
def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def sha(x): return hashlib.sha256(x).hexdigest()
def unique(pairs):
    d=dict(pairs); check(len(d)==len(pairs)); return d
def context(e):
    check(e.get("GITHUB_REPOSITORY")=="edmilsonalmeida-ai/general-comandante"
          and e.get("GITHUB_REF")=="refs/heads/main" and e.get("GITHUB_EVENT_NAME")=="workflow_dispatch"
          and e.get("GITHUB_RUN_ATTEMPT")=="1"
          and e.get("GITHUB_ACTOR")=="edmilsonalmeida-ai")
    run=e["GITHUB_RUN_ID"]; commit=e["GITHUB_SHA"]
    check(re.fullmatch("[1-9][0-9]{0,19}",run) and re.fullmatch("[0-9a-f]{40}",commit))
    return {"run":run,"attempt":"1","commit":commit,"task":TASK}
def host(role,e):
    if role=="producer":
        check(os.name=="nt" and e.get("RUNNER_NAME")=="GENERAL-LAB-WINDOWS"
              and e.get("COMPUTERNAME","").upper()=="DESKTOP-17H2JDJ"
              and e.get("RUNNER_ENVIRONMENT")=="self-hosted")
        return sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
    check(sys.platform=="linux" and e.get("RUNNER_ENVIRONMENT")=="github-hosted")
    boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    check(re.fullmatch("[0-9a-f-]{36}",boot))
    return sha(boot.encode())
def put(path,raw):
    with path.open("xb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
def get(path,limit):
    check(path.is_file() and not path.is_symlink())
    with path.open("rb") as f: b=f.read(limit+1)
    check(len(b)<=limit);return b
def emit(folder,stem,obj):
    key=Ed25519PrivateKey.generate()
    pub=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
    raw=canon(dict(obj,key=sha(pub)))
    put(folder/(stem+".pub"),pub)
    put(folder/(stem+".json"),raw)
    put(folder/(stem+".sig"),key.sign(raw))
def verify(folder,stem):
    check({p.name for p in folder.iterdir()}=={stem+".pub",stem+".json",stem+".sig"})
    raw=get(folder/(stem+".json"),4096)
    obj=json.loads(raw,object_pairs_hook=unique)
    check(canon(obj)==raw)
    pub=get(folder/(stem+".pub"),32); sig=get(folder/(stem+".sig"),64)
    check(len(pub)==32 and len(sig)==64 and obj.get("key")==sha(pub))
    Ed25519PublicKey.from_public_bytes(pub).verify(sig,raw)
    return obj,sha(raw)
def checkpoint(ctx,boot): return dict(ctx,role="producer",boot=boot,payload=PAYLOAD,stage="checkpoint",effects=0,provider_calls=0)
def validate_checkpoint(obj,ctx,boot):
    check({k:v for k,v in obj.items() if k!="key"}==checkpoint(ctx,boot))
def worker(folder):
    ctx=context(os.environ); boot=host("producer",os.environ)
    emit(folder,"checkpoint",checkpoint(ctx,boot))
    put(folder.parent/(folder.name+".ready"),b"READY")
    while True: time.sleep(1)
def produce(folder):
    ctx=context(os.environ); boot=host("producer",os.environ)
    folder.mkdir()
    allowed={"SYSTEMROOT","WINDIR","SYSTEMDRIVE","USERPROFILE","LOCALAPPDATA","TEMP","TMP","USERNAME","COMPUTERNAME",
             "GITHUB_REPOSITORY","GITHUB_REF","GITHUB_EVENT_NAME","GITHUB_RUN_ATTEMPT","GITHUB_ACTOR","GITHUB_RUN_ID","GITHUB_SHA","RUNNER_NAME","RUNNER_ENVIRONMENT"}
    env={k:v for k,v in os.environ.items() if k.upper() in allowed}
    p=subprocess.Popen([sys.executable,"-I","-B",str(Path(__file__).resolve()),"worker",str(folder.resolve())],
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)
    try:
        deadline=time.monotonic()+30
        while not ((folder.parent/(folder.name+".ready")).exists() and get(folder.parent/(folder.name+".ready"),5)==b"READY"):
            check(p.poll() is None and time.monotonic()<deadline); time.sleep(.1)
        # Wait until complete, verified signature; terminate only this child.
        # A partially committed frame fails closed; no retry.
        obj,stamp=verify(folder,"checkpoint");validate_checkpoint(obj,ctx,boot)
        check(p.poll() is None)
        p.kill();check(p.wait(timeout=5)!=0)
        check(get(folder.parent/(folder.name+".ready"),5)==b"READY")
        (folder.parent/(folder.name+".ready")).unlink()
        print(json.dumps({"status":"PRODUCER_INTERRUPTED","checkpoint_sha256":stamp,"effects":0,"provider_calls":0}))
    finally:
        if p.poll() is None:
            p.kill();p.wait(timeout=5)

def recover(folder,out,ctx,boot,expected):
    obj,stamp=verify(folder,"checkpoint")
    producer=sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
    validate_checkpoint(obj,ctx,producer)
    check(stamp==expected and boot!=producer)
    out.mkdir() # exclusive, deny repeat in same output location
    result=sha(canon(PAYLOAD))
    emit(out,"ack",dict(ctx,role="recovery",boot=boot,producer_boot=producer,checkpoint_sha256=stamp,
                        result_sha256=result,effects=1,provider_calls=0))
    ack,_=verify(out,"ack")
    check(ack["key"]!=obj["key"])
    print(json.dumps({"status":"RECOVERY_OK","checkpoint_sha256":stamp,"result_sha256":result,"effects":1,"provider_calls":0}))
def verify_pair(folder,out,ctx,expected):
    c,stamp=verify(folder,"checkpoint")
    producer=sha(b"GENERAL-LAB-WINDOWS/DESKTOP-17H2JDJ")
    validate_checkpoint(c,ctx,producer)
    a,ackstamp=verify(out,"ack")
    check(stamp==expected and a["key"]!=c["key"] and re.fullmatch("[0-9a-f]{64}",a["boot"]))
    check(a["boot"]!=producer)
    check({k:v for k,v in a.items() if k!="key"}==dict(ctx,role="recovery",boot=a["boot"],producer_boot=producer,checkpoint_sha256=stamp,result_sha256=sha(canon(PAYLOAD)),effects=1,provider_calls=0))
    return ackstamp
def main(argv):
    check(len(argv)>=2)
    op=argv[0]
    if op=="worker" and len(argv)==2: worker(Path(argv[1]))
    elif op=="produce" and len(argv)==2: produce(Path(argv[1]))
    elif op=="recover" and len(argv)==4:
        recover(Path(argv[1]),Path(argv[2]),context(os.environ),host("recovery",os.environ),argv[3])
    elif op=="verify" and len(argv)==4:
        ack=verify_pair(Path(argv[1]),Path(argv[2]),context(os.environ),argv[3])
        print(json.dumps({"status":"HANDOFF_VERIFIED","ack_sha256":ack,"effects":1,"provider_calls":0}))
    else: raise ValueError("handoff_denied")
if __name__=="__main__":
    try: main(sys.argv[1:])
    except BaseException: sys.exit("HANDOFF_STOP_NO_RETRY")

