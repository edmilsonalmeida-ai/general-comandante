"""Prospective six-role fixed transport. One allowlisted public GET per role, no secrets/retry."""
import base64,hashlib,json,os,re,subprocess,sys
from pathlib import Path
from core.colony_postgres_broker import canonical
from core.ring9_runtime import require
from general_executor.public_get44 import RawResponse,LOCAL,SIDRA,SIDRA_END
from types import MappingProxyType
PIN='c08da90c39af0642770c900e88c605f17ff7375ae514a2858580ec22d5a37eec'
TARGETS=MappingProxyType({'engenharia':('municipality',5103601),'ciencias':('population',5104807),'operacoes':('population',5105200),'governanca':('municipality',5103908),'vigia':('population',5107404),'conselho':('municipality',5107602)})
def target_url(role):
    require(type(role) is str and role in TARGETS)
    kind,code=TARGETS[role]
    return LOCAL+str(code) if kind=='municipality' else SIDRA+str(code)+SIDRA_END
WORKER=r"""
import base64,hashlib,json,pathlib,ssl,sys,types
def need(v):
    if not v:raise PermissionError
try:
    need(sys.flags.isolated==1 and sys.flags.dont_write_bytecode==1 and sys.flags.no_site==1)
    p=pathlib.Path(sys.argv[1]);need(len(sys.argv)==3 and p.is_absolute() and p.resolve(strict=True)==p)
    b=p.read_bytes();need(hashlib.sha256(b).hexdigest()=='c08da90c39af0642770c900e88c605f17ff7375ae514a2858580ec22d5a37eec')
    ctx=ssl.create_default_context();need(ctx.check_hostname is True and ctx.verify_mode==ssl.CERT_REQUIRED and ctx.keylog_filename is None and ctx.minimum_version>=ssl.TLSVersion.TLSv1_2)
    m=types.ModuleType('fixed_ibge_transport');sys.modules[m.__name__]=m;exec(compile(b,str(p),'exec'),m.__dict__)
    targets={'engenharia':('municipality',5103601),'ciencias':('population',5104807),'operacoes':('population',5105200),'governanca':('municipality',5103908),'vigia':('population',5107404),'conselho':('municipality',5107602)}
    role=sys.argv[2];need(role in targets);kind,code=targets[role]
    cap=m.Capability.MUNICIPALITY if kind=='municipality' else m.Capability.POPULATION
    expected='https://servicodados.ibge.gov.br/api/v1/localidades/municipios/'+str(code) if kind=='municipality' else 'https://apisidra.ibge.gov.br/values/t/4714/n6/'+str(code)+'/v/93/p/2022'
    spec=m.GetSpec(cap,code);need(spec.url==expected)
    raw=m.PublicGet(allowed=frozenset({cap})).fetch(spec)
    need(raw.url==spec.url and raw.status==200 and raw.encoding=='identity' and 0<len(raw.body)<=4096 and len(raw.content_type)<=256)
    print(json.dumps({'url':raw.url,'status':raw.status,'content_type':raw.content_type,'encoding':raw.encoding,'raw_base64':base64.b64encode(raw.body).decode('ascii')},sort_keys=True,separators=(',',':'),ensure_ascii=True))
except BaseException:sys.exit('G4_PILOT_PUBLIC_GET_STOP')
"""
def clean_env():
    return {**{k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','SYSTEMDRIVE','WINDIR'}},'LANG':'C.UTF-8'}
def parse(raw,role):
    url=target_url(role)
    require(type(raw) is bytes and 0<len(raw)<=6144)
    def pairs(kv):
        x=dict(kv);require(len(x)==len(kv));return x
    r=json.loads(raw,object_pairs_hook=pairs)
    require(raw in (canonical(r)+b'\n',canonical(r)+b'\r\n') and type(r) is dict and set(r)=={'url','status','content_type','encoding','raw_base64'}
        and r['url']==url and type(r['status']) is int and r['status']==200 and r['encoding']=='identity'
        and type(r['content_type']) is str and 0<len(r['content_type'])<=256 and type(r['raw_base64']) is str)
    body=base64.b64decode(r['raw_base64'],validate=True);require(0<len(body)<=4096)
    return RawResponse(url,200,r['content_type'],body,'identity')
def fetch_once(role):
    target_url(role)
    from general_executor import public_get44
    p=Path(public_get44.__file__).resolve(strict=True)
    require(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==PIN)
    # Never inherit the Neon CA/credentials or user proxy overrides. This public
    # TLS worker uses normal system certificate validation, not a bypass.
    out=subprocess.run([sys.executable,'-I','-B','-S','-c',WORKER,str(p),role],
        stdin=subprocess.DEVNULL,capture_output=True,env=clean_env(),timeout=22,check=False)
    require(out.returncode==0 and out.stderr==b'')
    return parse(out.stdout,role)
