"""Installed GENERAL resource gateway. Default is plan-only; --execute invokes a resource."""
import argparse,contextlib,ctypes,hashlib,importlib.util,json,os,re,subprocess,sys
from pathlib import Path
from resource_policy import codex_allowed,deepseek_decision

class Blob(ctypes.Structure):
    _fields_=[('size',ctypes.c_uint32),('data',ctypes.POINTER(ctypes.c_ubyte))]
def protect(data,decrypt=False):
    if os.name!='nt':raise RuntimeError('WINDOWS_DPAPI_REQUIRED')
    buf=ctypes.create_string_buffer(data);source=Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)));target=Blob()
    crypto=ctypes.windll.crypt32;fn=crypto.CryptUnprotectData if decrypt else crypto.CryptProtectData
    if not fn(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target)):raise ctypes.WinError()
    try:return ctypes.string_at(target.data,target.size)
    finally:
        free=ctypes.windll.kernel32.LocalFree;free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p;free(target.data)
def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
def clean_codex_env():
    env=dict(os.environ)
    for k in list(env):
        if k.endswith('_API_KEY') or k in {'OPENAI_BASE_URL','CODEX_ACCESS_TOKEN','OPENAI_ACCESS_TOKEN'}:env.pop(k,None)
    return env

def choose(task):
    if task.get('domain')!='GENERAL':return {'resource':'none','reason':'GENERAL_SCOPE_REQUIRED'}
    if not str(task.get('objective','')).strip() or not str(task.get('expected_delivery','')).strip():return {'resource':'none','reason':'OBJECTIVE_AND_DELIVERY_REQUIRED'}
    eligible=codex_allowed(normal_agent_failed=task.get('normal_agent_failed',False),failure_evidence=task.get('failure_evidence',[]),normal_agent_attempted=task.get('normal_agent_attempted',False),difficulty_evidence=task.get('difficulty_evidence',[]),expected_delivery=task['expected_delivery'])
    requested=task.get('resource','auto')
    if requested=='codex' or (requested=='auto' and eligible and task.get('task_type') in {'code','build','repair'}):return {'resource':'codex' if eligible else 'none','reason':'EVIDENCED_DIFFICULTY' if eligible else 'NORMAL_AGENT_MUST_TRY_FIRST'}
    if requested=='deepseek' or (requested=='auto' and task.get('deepseek_benefit')):
        if not str(task.get('deepseek_benefit','')).strip():return {'resource':'none','reason':'DEFINE_DEEPSEEK_BENEFIT'}
        return {'resource':'deepseek','reason':'OBJECTIVE_TARGETED_ASSISTANCE'}
    return {'resource':'normal','reason':'CONTINUE_NORMAL_AGENT'}

@contextlib.contextmanager
def lock(root):
    path=root/'resources.lock';path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        f.seek(0);f.write(b'0');f.flush();f.seek(0)
        if os.name=='nt':
            import msvcrt;msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
        else:
            import fcntl;fcntl.flock(f.fileno(),fcntl.LOCK_EX)
        try:yield
        finally:
            f.seek(0)
            if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def dispatch(task,root,execute=False):
    decision=choose(task)
    if decision['resource'] in {'none','normal'} or not execute:return {**decision,'executed':False}
    identifier=task.get('mission_id','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',identifier):return {'executed':False,'reason':'VALID_MISSION_ID_REQUIRED'}
    cfg=json.loads((root/'resources.json').read_text(encoding='utf-8'))
    work=root/'missions'/identifier;work.mkdir(parents=True,exist_ok=True)
    prompt='Objetivo: '+task['objective']+'\nEntrega verificável: '+task['expected_delivery']+'\nContexto autorizado GENERAL:\n'+str(task.get('context',''))
    if decision['resource']=='codex':
        command=cfg['codex_command'];env=clean_codex_env()
        status=subprocess.run(command+['login','status'],capture_output=True,text=True,timeout=30,env=env)
        if status.returncode or 'chatgpt' not in (status.stdout+status.stderr).lower():return {'executed':False,'reason':'CHATGPT_LOGIN_REQUIRED','login_launcher':cfg['login_launcher']}
        output=work/'codex_result.txt';stdout=work/'codex_trace.jsonl';stderr=work/'codex_error.log'
        args=command+['--ask-for-approval','never','--sandbox','workspace-write','-c','sandbox_workspace_write.network_access=false','exec','--skip-git-repo-check','--json','--cd',str(work),'--output-last-message',str(output),prompt+'\nTrabalhe somente nesta missão; não leia credenciais, não use APIs pagas, não faça compras ou implantação.']
        with stdout.open('w',encoding='utf-8') as out,stderr.open('w',encoding='utf-8') as err:
            p=subprocess.Popen(args,stdout=out,stderr=err,env=env)
            try:code=p.wait(timeout=600)
            except subprocess.TimeoutExpired:
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True)
                else:p.kill()
                return {'executed':True,'resource':'codex','reason':'TIMEOUT_NO_API_FALLBACK'}
        return {'executed':True,'resource':'codex','process_succeeded':code==0,'output':str(output),'requires_delivery_verification':True}
    client_path=root/'general_deepseek.py';spec=importlib.util.spec_from_file_location('general_client',client_path);client=importlib.util.module_from_spec(spec);spec.loader.exec_module(client)
    client.LEDGER_PATH=Path(cfg['ledger_path']);client.RECEIPT_DIR=work/'provider_receipts'
    key_path=root/'deepseek_key.dpapi'
    if not key_path.is_file():return {'executed':False,'reason':'GENERAL_DEEPSEEK_KEY_MISSING'}
    key=protect(key_path.read_bytes(),decrypt=True).decode();os.environ['DEEPSEEK_API_KEY']=key
    max_tokens=min(int(task.get('max_tokens',768)),1024)
    if max_tokens<1:return {'executed':False,'reason':'INVALID_TOKEN_LIMIT'}
    fingerprint=hashlib.sha256(json.dumps({'prompt':prompt,'model':'deepseek-flash','max_tokens':max_tokens},sort_keys=True).encode()).hexdigest();state_path=work/'deepseek_state.json'
    with lock(root):
        state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {'spent_or_reserved_usd':0,'calls':0,'responses':{}}
        if fingerprint in state['responses']:return {'executed':False,'resource':'deepseek','reason':'REUSE_PRIOR_RESPONSE','output':state['responses'][fingerprint]}
        if state.get('pending'):return {'executed':False,'reason':'RECONCILE_UNRESOLVED_CALL_BEFORE_RETRY'}
        if state['calls']>=16:return {'executed':False,'reason':'MISSION_CALL_LIMIT_REACHED'}
        from datetime import datetime,timezone
        month=datetime.now(timezone.utc).strftime('%Y-%m');pending_total=0.0
        for reservation in (root/'missions').glob('*/deepseek_state.json'):
            prior=json.loads(reservation.read_text(encoding='utf-8'))
            if prior.get('pending') and prior.get('pending_month')==month:pending_total+=float(prior['pending_reservation_usd'])
        estimate=client.worst_case_cost('deepseek-flash',len(prompt),max_tokens);balance=client.balance_usd(key)
        gate=deepseek_decision(objective=task['objective'],expected_delivery=task['expected_delivery'],balance_usd=balance,estimated_next_usd=estimate,mission_spent_usd=state['spent_or_reserved_usd'],month_spent_usd=client.month_spent()+pending_total,mission_cap_usd=str(cfg['deepseek_mission_cap_usd']),month_cap_usd=str(cfg['deepseek_month_cap_usd']))
        if not gate['allowed']:return {**gate,'executed':False}
        state['spent_or_reserved_usd']+=estimate;state['pending']=True;state['pending_month']=month;state['pending_reservation_usd']=estimate;save(state_path,state)
        try:result=client.run(prompt,max_tokens,'deepseek-flash')
        except Exception as exc:return {'executed':False,'reason':'CALL_UNCERTAIN_RESERVATION_RETAINED','error_type':type(exc).__name__}
        cost=float(result['receipt']['estimated_cost_usd']);state['spent_or_reserved_usd']+=cost-estimate;state['pending']=False;state['calls']+=1
        output=work/('deepseek_'+fingerprint[:16]+'.json');save(output,result);state['responses'][fingerprint]=str(output);save(state_path,state)
        return {'executed':True,'resource':'deepseek','estimated_cost_usd':cost,'output':str(output),'requires_delivery_verification':True,'automatic_topup':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('task_file');p.add_argument('--execute',action='store_true');a=p.parse_args()
    root=Path(__file__).resolve().parent;task=json.loads(Path(a.task_file).read_text(encoding='utf-8'));print(json.dumps(dispatch(task,root,a.execute),ensure_ascii=False))
if __name__=='__main__':main()
