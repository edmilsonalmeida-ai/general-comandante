"""Fixed GENERAL Windows -> WSL public-readiness transport only."""
import hashlib,json,os,pathlib,re,subprocess,sys
LINUX_SHA='1fe4f776492a6d9298473e9a7233486485fea38ce224834ea2210ac4d0cfc4e5'
EXPECTED={'RUNNER_NAME':'GENERAL-LAB-WINDOWS','GITHUB_ACTOR':'edmilsonalmeida-ai','GITHUB_ACTOR_ID':'334182461',
          'GITHUB_TRIGGERING_ACTOR':'edmilsonalmeida-ai','GITHUB_REF':'refs/heads/main','GITHUB_EVENT_NAME':'workflow_dispatch',
          'GITHUB_REPOSITORY':'edmilsonalmeida-ai/general-comandante','GITHUB_REPOSITORY_ID':'1389293938','GITHUB_RUN_ATTEMPT':'1',
          'GITHUB_ACTIONS':'true','GITHUB_REPOSITORY_OWNER':'edmilsonalmeida-ai','RUNNER_OS':'Windows','RUNNER_ARCH':'X64',
          'GITHUB_WORKFLOW_REF':'edmilsonalmeida-ai/general-comandante/.github/workflows/general35-d3-wsl-public-preflight-lab.yml@refs/heads/main'}
SAFE_ENV={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','USERPROFILE','LOCALAPPDATA','TEMP','TMP','USERNAME','COMPUTERNAME'}
FIXED={'status':'D3_WSL_PUBLIC_PREFLIGHT_ONLY','wsl_identity_verified':True,'system_dependencies_expected':10,
       'frozen_runner_sha256':'116534407ca368680eff006fd617913ea66347ec9f706b55ee6f761f66617564',
       'frozen_restore_sha256':'c007d54acc27dbd28dc6a875d5007841b6eb631afab3b43d36b85183083e24de',
       'frozen_elf_manifest_sha256':'a913e82a4c729a260e93f906d8e23c31612015a057fc39f876ae204a5d8787be',
       'canary_allowed':False,'heldout_allowed':False,'model_downloaded':False,'provider_calls':0,'paid_usd':0,'operational_go':False}
BOOLS=('python_supported','cpu_two_available','bwrap_available','readelf_available','seccomp_available','frozen_system_compatible','isolation_verified','prerequisites_match')
def require(ok):
    if not ok:raise ValueError('D3_WSL_WINDOWS_STOP')
def parse(raw):
    require(type(raw) is bytes and 0<len(raw)<=4096)
    def unique(pairs):
        require(len(pairs)==len(dict(pairs)));return dict(pairs)
    result=json.loads(raw,object_pairs_hook=unique)
    require(type(result) is dict and set(result)==set(FIXED)|set(BOOLS)|{'system_dependencies_matching'})
    require(all(type(result[k]) is type(v) and result[k]==v for k,v in FIXED.items()))
    require(all(type(result[k]) is bool for k in BOOLS))
    m=result['system_dependencies_matching'];require(type(m) is int and 0<=m<=10 and result['frozen_system_compatible']==(m==10))
    require(not result['isolation_verified'] or all(result[k] for k in ('python_supported','bwrap_available','seccomp_available')))
    require(result['prerequisites_match']==all(result[k] for k in BOOLS if k!='prerequisites_match'))
    return result
def command(source,wsl):
    require(type(source) is bytes and 0<len(source)<=16000 and hashlib.sha256(source).hexdigest()==LINUX_SHA)
    require(type(wsl) is str and wsl.casefold()==r'C:\Windows\System32\wsl.exe'.casefold())
    return [wsl,'--distribution','Ubuntu-24.04','--user','user','--cd','/tmp','--exec','/usr/bin/env','-i','LC_ALL=C','PATH=/usr/bin:/bin','/usr/bin/python3','-I','-B','-S','-']
def validate_environment(env):
    require(all(env.get(k)==v for k,v in EXPECTED.items()) and env.get('RUNNER_DEBUG')!='1')
    sha=env.get('GITHUB_SHA');runid=env.get('GITHUB_RUN_ID')
    require(type(sha) is str and re.fullmatch('[0-9a-f]{40}',sha) and env.get('GITHUB_WORKFLOW_SHA')==sha and type(runid) is str and re.fullmatch('[1-9][0-9]{0,19}',runid))
    require(env.get('SystemRoot','').casefold()==r'C:\Windows'.casefold())
    safe={k:v for k,v in env.items() if k.upper() in SAFE_ENV}
    safe['PATH']=r'C:\Windows\System32'
    return safe,sha,runid
def launch(source):
    require(sys.platform=='win32' and sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)
    safe,sha,runid=validate_environment(os.environ)
    path=pathlib.Path(r'C:\Windows\System32\wsl.exe')
    require(path.is_file() and path.resolve(strict=True)==path)
    p=subprocess.run(command(source,str(path)),env=safe,input=source,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=65,check=False)
    require(p.returncode==0 and not p.stderr)
    result=parse(p.stdout)
    print(json.dumps({**result,'source_sha':sha,'linux_probe_sha256':LINUX_SHA,'run_id':runid,'windows_transport_verified':True},sort_keys=True,separators=(',',':')),flush=True)
    return 0
