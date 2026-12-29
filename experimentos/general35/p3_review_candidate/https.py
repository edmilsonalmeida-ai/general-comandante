"""GENERAL #35 D3 public GitHub HTTPS collector, inactive host-only library.

No dispatch, grant, POST, token, agent route, workflow or native trust anchor.
Only the protected future host may call collect with its independently pinned
ExpectedJob. This library verifies bounded public source responses; it does
not prove protected host attestation, actual owner authority or actor sessions.
"""
import base64,hashlib,json,os,re,subprocess,sys,time
from pathlib import Path
from core.colony_postgres_broker import canonical
from core import d3_pilot_approval35 as a

WORKER="# Isolated stdlib HTTPS worker, no application imports or credentials.\nimport base64,email.utils,hashlib,http.client,json,re,ssl,sys,time\nfrom urllib.parse import urlsplit\nREPO='edmilsonalmeida-ai/general-comandante'\nPATH='.github/workflows/general35-p3-review-lab.yml'\nD2_RUN=52085302400\nCAPS={'approval':32768,'attempt':131072,'pending':16384,'workflow_source':65536,'environment':32768}\nDEADLINE=24\ndef require(ok):\n    if not ok:raise PermissionError('D3_HTTPS_WORKER_REFUSED')\ndef unique(pairs):\n    out=dict(pairs);require(len(out)==len(pairs));return out\ndef urls(run_id,head_sha):\n    require(type(run_id) is int and run_id>0 and run_id not in (D2_RUN,52382001781,52368342996,52386375952,52420803371,52428250118,52431580349,52436555886) and\n            type(head_sha) is str and re.fullmatch('[0-9a-f]{40}',head_sha))\n    base='https://api.github.com/repos/'+REPO+'/actions/runs/'+str(run_id)\n    return {'approval':base+'/approvals','attempt':base+'/attempts/1',\n            'pending':base+'/pending_deployments',\n            'environment':'https://api.github.com/repos/'+REPO+'/environments/lab',\n            'workflow_source':'https://raw.githubusercontent.com/'+REPO+'/'+head_sha+'/'+PATH}\ndef remaining(deadline):\n    left=deadline-time.monotonic();require(left>0);return min(left,8.0)\ndef header(response,name):\n    values=[v for k,v in response.getheaders() if k.lower()==name]\n    require(len(values)<=1 and all(type(v) is str and len(v)<=8192 for v in values))\n    return values[0] if values else None\ndef freshness(response,dynamic,now):\n    # Owner approval/run/deployment history must be an observed fresh response,\n    # never a known cached/stale/paginated fragment. Immutable source can be\n    # cached only because caller will verify reviewed commit and raw hash.\n    require(header(response,'link') is None and header(response,'location') is None)\n    if not dynamic:return {'mode':'IMMUTABLE_PIN_REQUIRED','server_date':None,'age':None}\n    date=header(response,'date');age=header(response,'age')\n    require(type(date) is str and (age is None or age=='0'))\n    stamp=email.utils.parsedate_to_datetime(date)\n    require(stamp.utcoffset() is not None and stamp.utcoffset().total_seconds()==0)\n    seconds=int(stamp.timestamp());require(0<=now-seconds<=15)\n    require(header(response,'warning') is None)\n    for name in ('x-cache','cf-cache-status','cache-status'):\n        value=header(response,name)\n        require(value is None or not re.search(r'hit|stale',value,re.I))\n    hits=header(response,'x-cache-hits');require(hits is None or hits=='0')\n    return {'mode':'FRESH_DATE_NO_KNOWN_CACHE','server_date':seconds,'age':0 if age=='0' else None}\ndef read_one(kind,url,cap,deadline):\n    require(kind in CAPS and cap==CAPS[kind])\n    parsed=urlsplit(url)\n    dynamic=kind!='workflow_source'\n    require(parsed.scheme=='https' and parsed.netloc==('api.github.com' if dynamic else 'raw.githubusercontent.com')\n            and parsed.username is None and parsed.password is None and parsed.port is None\n            and not parsed.query and not parsed.fragment)\n    if kind=='environment':\n        require(parsed.path=='/repos/'+REPO+'/environments/lab')\n    elif dynamic:\n        suffix={'approval':'approvals','attempt':'attempts/1','pending':'pending_deployments'}[kind]\n        match=re.fullmatch('/repos/'+re.escape(REPO)+'/actions/runs/([1-9][0-9]*)/'+suffix,parsed.path)\n        require(match is not None and int(match.group(1)) not in (D2_RUN,52382001781,52368342996,52386375952,52420803371,52428250118,52431580349,52436555886))\n    else:\n        require(re.fullmatch('/'+re.escape(REPO)+'/[a-f0-9]{40}/'+re.escape(PATH),parsed.path))\n    # Direct http.client has no proxy or automatic redirects.\n    context=ssl.create_default_context()\n    require(context.check_hostname is True and context.verify_mode==ssl.CERT_REQUIRED)\n    context.minimum_version=ssl.TLSVersion.TLSv1_2\n    conn=http.client.HTTPSConnection(parsed.hostname,443,timeout=remaining(deadline),context=context)\n    response=None\n    try:\n        conn.connect()\n        require(conn.sock is not None and bool(conn.sock.getpeercert()))\n        conn.sock.settimeout(remaining(deadline))\n        headers={'User-Agent':'GENERAL-D3-readonly-review/1','Accept-Encoding':'identity',\n                 'Cache-Control':'no-cache, no-store, max-age=0','Pragma':'no-cache',\n                 'Accept':'application/vnd.github+json' if dynamic else 'text/plain'}\n        if dynamic:headers['X-GitHub-Api-Version']='2022-11-28'\n        conn.request('GET',parsed.path,headers=headers)\n        if conn.sock is not None:conn.sock.settimeout(remaining(deadline))\n        response=conn.getresponse();require(type(response.status) is int and response.status==200)\n        require(header(response,'content-encoding') in (None,'identity'))\n        ctype=header(response,'content-type')\n        require(type(ctype) is str and ctype.split(';',1)[0].strip().lower() in\n                (('application/json','application/vnd.github+json') if dynamic else ('text/plain',)))\n        length=header(response,'content-length');transfer=header(response,'transfer-encoding')\n        require(transfer in (None,'chunked') and not (length is not None and transfer is not None))\n        if length is not None:require(re.fullmatch('[0-9]{1,7}',length) and 0<int(length)<=cap)\n        fresh=freshness(response,dynamic,int(time.time()))\n        parts=[];size=0\n        while True:\n            r=remaining(deadline)\n            if conn.sock is not None:conn.sock.settimeout(r)\n            part=response.read(min(16384,cap+1-size))\n            require(type(part) is bytes)\n            if not part:break\n            size+=len(part);require(size<=cap);parts.append(part)\n        require(remaining(deadline)>0 and size>0 and (length is None or int(length)==size))\n        raw=b''.join(parts);observed=int(time.time())\n        if dynamic:require(0<=observed-fresh['server_date']<=15)\n        return {'url':url,'final_url':url,'method':'GET','status':200,'redirects':0,\n                'tls_verified':True,'raw_length':size,'raw_sha256':hashlib.sha256(raw).hexdigest(),\n                'observed':observed,'freshness':fresh,'raw_base64':base64.b64encode(raw).decode('ascii')}\n    finally:\n        if response is not None:response.close()\n        conn.close()\ndef run(payload):\n    require(type(payload) is dict and payload.keys()=={'run_id','head_sha'})\n    deadline=time.monotonic()+DEADLINE\n    locations=urls(payload['run_id'],payload['head_sha'])\n    out={}\n    # Verify attempt then approval/pending close together, immutable code last.\n    for kind in ('attempt','approval','pending','environment','workflow_source'):\n        out[kind]=read_one(kind,locations[kind],CAPS[kind],deadline)\n    require(remaining(deadline)>0)\n    return out\nif __name__=='__main__':\n    try:\n        require(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.flags.no_site)\n        raw=sys.stdin.buffer.read(513);require(0<len(raw)<=512)\n        payload=json.loads(raw.decode('ascii'),object_pairs_hook=unique)\n        print(json.dumps(run(payload),sort_keys=True,separators=(',',':'),allow_nan=False))\n    except BaseException:sys.exit('D3_HTTPS_WORKER_STOP_READ_ONLY')\n"
OUTER_DEADLINE=28
CAPS={**a.CAPS,'environment':32768}
MAX_PIPE=4*((sum(CAPS.values())+2)//3)+16384

def require(ok):
    if not ok:raise PermissionError('D3_HTTPS_COLLECTOR_REFUSED')

def clean_env():
    # Whitelist only process bootstrap variables. Never inherit HTTP(S)_PROXY,
    # ALL_PROXY, NO_PROXY, provider credentials, SSL_CERT_* or SSLKEYLOGFILE.
    keep={'SYSTEMROOT','WINDIR','SYSTEMDRIVE'}
    out={k:v for k,v in os.environ.items() if k.upper() in keep}
    out['LANG']='C.UTF-8'
    return out

def urls(job):
    return {**job.urls(),'environment':'https://api.github.com/repos/'+a.REPO+'/environments/lab'}

def check_environment(raw):
    env=a.parse(raw)
    require(type(env) is dict and type(env.get('id')) is int and env['id']==a.ENV_ID
            and env.get('name')==a.ENV and env.get('can_admins_bypass') is False)
    rules=env.get('protection_rules')
    require(type(rules) is list and len(rules)==2 and all(type(r) is dict for r in rules))
    indexed={r.get('type'):r for r in rules}
    require(indexed.keys()=={'required_reviewers','branch_policy'})
    reviewer=indexed['required_reviewers'];branch=indexed['branch_policy']
    require(type(reviewer.get('id')) is int and reviewer['id']==77352001
            and reviewer.get('prevent_self_review') is False
            and type(branch.get('id')) is int and branch['id']==77352010)
    users=reviewer.get('reviewers')
    require(type(users) is list and len(users)==1 and type(users[0]) is dict
            and users[0].get('type')=='User' and a.is_owner(users[0].get('reviewer')))
    policy=env.get('deployment_branch_policy')
    require(type(policy) is dict and policy.keys()=={'protected_branches','custom_branch_policies'}
            and policy['protected_branches'] is False and policy['custom_branch_policies'] is True)

def validate_package(job,pkg,now):
    """Pure response-package check, not proof of its source or native authority."""
    require(type(job) is a.ExpectedJob and type(pkg) is dict and pkg.keys()==CAPS.keys()
            and type(now) is int)
    locations=urls(job);raws={};pins=[]
    for kind,cap in CAPS.items():
        row=pkg[kind]
        require(type(row) is dict and row.keys()=={'url','final_url','method','status','redirects',
                'tls_verified','raw_length','raw_sha256','observed','freshness','raw_base64'})
        require(row['url']==row['final_url']==locations[kind] and row['method']=='GET'
                and type(row['status']) is int and row['status']==200
                and type(row['redirects']) is int and row['redirects']==0 and row['tls_verified'] is True)
        n=row['raw_length'];stamp=row['observed'];encoded=row['raw_base64']
        require(type(n) is int and 0<n<=cap and type(stamp) is int and 0<=now-stamp<=a.TTL
                and type(encoded) is str and len(encoded)<=4*((cap+2)//3))
        raw=base64.b64decode(encoded,validate=True)
        require(len(raw)==n and hashlib.sha256(raw).hexdigest()==row['raw_sha256'])
        fresh=row['freshness']
        require(type(fresh) is dict and fresh.keys()=={'mode','server_date','age'})
        if kind=='workflow_source':
            require(fresh=={'mode':'IMMUTABLE_PIN_REQUIRED','server_date':None,'age':None})
        else:
            require(fresh['mode']=='FRESH_DATE_NO_KNOWN_CACHE'
                    and type(fresh['server_date']) is int and 0<=stamp-fresh['server_date']<=15
                    and (fresh['age'] is None or type(fresh['age']) is int and fresh['age']==0))
        raws[kind]=raw
        pins.append([kind,locations[kind],n,row['raw_sha256'],stamp,fresh])
    a.check_workflow(job,raws['workflow_source']);a.check_attempt(job,raws['attempt'])
    a.check_approval(raws['approval']);a.check_pending(raws['pending'])
    require(a.parse(raws['approval'])[0]['environments'][0]['can_admins_bypass'] is False)
    check_environment(raws['environment'])
    return a.hash_obj(['P3-REVIEW-HTTPS-READBACK-V1',job.id,pins])

def _collect_package(job,*,expected_job_sha256):
    """Private in-process reader for the prospective gate. No raw output or public API.
    No caller-supplied raw JSON/observations, proxies, URL, token or redirect.
    Subprocess hard timeout bounds even DNS/TLS/slow drip; no retry.
    Never log raw responses or stderr. No actual native authority is asserted.
    """
    try:
        require(type(job) is a.ExpectedJob and expected_job_sha256==job.id
                and sys.flags.isolated and sys.flags.dont_write_bytecode)
        interpreter=Path(sys.executable)
        require(interpreter.is_absolute() and interpreter.is_file())
        payload=canonical({'run_id':job.run_id,'head_sha':job.head_sha})
        require(0<len(payload)<=512)
        result=subprocess.run([str(interpreter),'-I','-B','-S','-c',WORKER],
            input=payload,capture_output=True,env=clean_env(),timeout=OUTER_DEADLINE,check=False)
        require(result.returncode==0 and not result.stderr and type(result.stdout) is bytes
                and 0<len(result.stdout)<=MAX_PIPE)
        pkg=a.parse(result.stdout)
        require(result.stdout in (canonical(pkg)+b"\n",canonical(pkg)+b"\r\n"))
        digest=validate_package(job,pkg,int(time.time()))
        return pkg,digest
    except Exception:raise PermissionError('D3_HTTPS_COLLECTOR_RECONCILE_ONLY') from None


def collect(job,*,expected_job_sha256):
    """Public sanitized receipt only; no native authorization."""
    _,digest=_collect_package(job,expected_job_sha256=expected_job_sha256)
    return {'status':'PUBLIC_HTTPS_READBACK_MATCH_NOT_AUTHORIZATION',
            'evidence_sha256':digest,'readback_match':True,'dispatch_authorized':False,
            'native_owner_approval_proven':False,'native_actor_sessions_proven':False,
            'native_host_lease_proven':False,'durable_fence_proven':False,
            'protected_host_attestation_proven':False,'environment_policy_configuration_match':True,
            'environment_reviewer_enforcement_proven':False,'branch_pattern_verified':False,
            'independent_reviewer_proven':False}
