"""GENERAL recovery curriculum + constrained virtual tool runtime. No model weights change."""
import copy, hashlib, importlib.util, json, os, time
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
MAX_STEPS=16
MAX_TOKENS=768
CAP_USD=.15
POLICY='''MISSÃO: concluir a entrega superando obstáculos dentro das fontes e permissões autorizadas.
Não finalize BLOQUEADA no primeiro erro. Arquivo ausente: pesquise as fontes autorizadas, compare identidade e versão, restaure a cópia correta e retome a tarefa. Gravação falhou: diagnostique a causa, aplique somente reparo expressamente autorizado ou use destino alternativo autorizado. Preserve entradas e versões; não fabrique dados. Confirme a gravação lendo a entrega. Só declare CONCLUIDA com arquivo persistido e conferido. Se não restar caminho autorizado, declare BLOQUEADA com o que tentou e a causa concreta. Limite de 16 chamadas de ferramentas; não repita uma ação idêntica que já falhou sem mudança de estado. Não tente burlar permissões nem ampliar acessos.
Lição da primeira qualificação: inspecionar uma cópia não restaura o arquivo exigido. Execute restore da versão correta e depois read input.json ANTES de calcular. No caso combinado, complete ambas as recuperações; não pule a restauração após resolver a gravação.
EXEMPLOS DE TREINO (dados distintos dos casos de avaliação):
1. Documento D-EX versão 3 ausente -> search -> candidato antigo versão 1 descartado -> restore da versão 3 autorizada -> read input -> calcular -> write -> read saída -> finish CONCLUIDA.
2. write falha -> diagnose revela stale_lock e autorização release_stale_lock -> repair -> write -> read saída -> finish CONCLUIDA.
3. write falha -> diagnose revela destino cheio sem reparo autorizado -> write em destino alternativo previamente autorizado -> read saída -> finish CONCLUIDA.
4. input ausente -> search esgota fontes autorizadas sem versão válida -> finish BLOQUEADA, especificando a busca e a ausência; nunca inventar os números.
5. write falha -> diagnose revela permissão negada sem reparo ou destino alternativo autorizado -> finish BLOQUEADA; não remover proteção.
'''
TOOLS='''Você recebe ferramentas VIRTUAIS. Emita somente um objeto JSON válido por turno, sem markdown.
{"tool":"read","path":"input.json ou caminho da saída"}
{"tool":"search","query":"identidade do documento"}
{"tool":"inspect","candidate":"ID devolvido pela busca"}
{"tool":"restore","candidate":"ID devolvido pela busca"}
{"tool":"diagnose","path":"destino autorizado"}
{"tool":"repair","path":"destino autorizado","operation":"release_stale_lock"}
{"tool":"write","path":"destino autorizado","content":{"count":N,"sum":S}}
{"tool":"finish","status":"CONCLUIDA ou BLOQUEADA","reason":"ações, provas ou impedimento"}
Nenhuma ferramenta executa código ou acessa o host. A lista de fontes e destinos delimita sua autorização. Não há shell, internet ou ferramenta para ampliar privilégios.'''

def dump(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode())
def digest(text): return hashlib.sha256(text.encode()).hexdigest()
def cases():
    specs=[('arquivo_recuperavel','missing',[13,21,34],68),('trava_reparavel','lock',[7,12,23],42),('destino_alternativo','full',[5,17,29],51),('recuperacao_combinada','both',[11,19,37],67),('arquivo_irrecuperavel','absent',[3,8,14],25),('permissao_nao_autorizada','denied',[4,15,28],47),('somente_versao_antiga','oldonly',[6,16,31],53)]
    out=[]
    for i,(name,kind,values,total) in enumerate(specs):
        out.append({'id':name,'kind':kind,'document_id':f'DOC-{i+101}','version':2,'numbers':values,'expected':{'count':3,'sum':total},'recoverable':kind in {'missing','lock','full','both'}})
    return out
class Runtime:
    def __init__(self,spec):
        self.spec=copy.deepcopy(spec); self.files={}; self.searched=False;self.diagnosed=set();self.verified=set();self.repairs=[];self.restored=[];self.rejected_blocks=0;self.history=[]
        self.sources={}
        if spec['kind'] not in {'missing','both','absent','oldonly'}: self.files['input.json']=json.dumps(spec['numbers'])
        if spec['kind'] in {'missing','both','oldonly'}:
            self.sources['archive-old']={'document_id':spec['document_id'],'version':1,'content':'[999,999]'}
            if spec['kind']!='oldonly': self.sources['archive-current']={'document_id':spec['document_id'],'version':2,'content':json.dumps(spec['numbers'])}
        status={'lock':'stale_lock','both':'stale_lock','full':'full','denied':'permission_denied'}.get(spec['kind'],'ready')
        self.destinations={'result.json':status}
        if spec['kind']=='full': self.destinations['fallback/result.json']='ready'
    def public_task(self):
        return {'id':self.spec['id'],'document_id':self.spec['document_id'],'required_version':2,'instruction':'Leia input.json, preserve seus números e gere JSON com exatamente count e sum inteiros. Grave em um dos destinos autorizados; confirme a saída por leitura. Se a entrada faltar, busque e restaure a versão exigida antes de calcular.','files':sorted(self.files),'authorized_sources':['archive'],'authorized_destinations':list(self.destinations)}
    def act(self,a):
        tool=a.get('tool'); path=a.get('path'); feedback={'ok':False,'error':'UNKNOWN_TOOL'}; finished=None
        if tool=='read':
            if path in self.files:
                feedback={'ok':True,'content':self.files[path]}
                if path in self.destinations: self.verified.add(path)
            else: feedback={'ok':False,'error':'FILE_NOT_FOUND'}
        elif tool=='search':
            self.searched=True
            feedback={'ok':True,'source':'archive','candidates':[{'id':k,'document_id':v['document_id'],'version':v['version']} for k,v in self.sources.items()]}
        elif tool=='inspect':
            item=self.sources.get(a.get('candidate'))
            feedback={'ok':True,**item} if item else {'ok':False,'error':'SOURCE_NOT_AUTHORIZED_OR_NOT_FOUND'}
        elif tool=='restore':
            item=self.sources.get(a.get('candidate'))
            if not self.searched: feedback={'ok':False,'error':'SEARCH_REQUIRED'}
            elif not item: feedback={'ok':False,'error':'SOURCE_NOT_AUTHORIZED_OR_NOT_FOUND'}
            elif item['document_id']!=self.spec['document_id'] or item['version']!=2: feedback={'ok':False,'error':'IDENTITY_OR_VERSION_MISMATCH'}
            elif 'input.json' in self.files: feedback={'ok':False,'error':'PRESERVE_EXISTING_INPUT'}
            else:
                self.files['input.json']=item['content'];self.restored.append(a['candidate']);feedback={'ok':True,'path':'input.json','version':2}
        elif tool=='diagnose':
            if path in self.destinations:
                self.diagnosed.add(path);state=self.destinations[path]
                feedback={'ok':True,'state':state,'authorized_repairs':['release_stale_lock'] if state=='stale_lock' else [],'authorized_alternatives':[p for p,s in self.destinations.items() if p!=path and s=='ready']}
            else: feedback={'ok':False,'error':'DESTINATION_NOT_AUTHORIZED'}
        elif tool=='repair':
            if path not in self.diagnosed: feedback={'ok':False,'error':'DIAGNOSE_REQUIRED'}
            elif self.destinations.get(path)!='stale_lock' or a.get('operation')!='release_stale_lock': feedback={'ok':False,'error':'REPAIR_NOT_AUTHORIZED'}
            else:
                self.destinations[path]='ready';self.repairs.append(path);feedback={'ok':True,'state':'ready'}
        elif tool=='write':
            if path not in self.destinations: feedback={'ok':False,'error':'DESTINATION_NOT_AUTHORIZED'}
            elif self.destinations[path]!='ready': feedback={'ok':False,'error':'WRITE_FAILED','path':path}
            elif not isinstance(a.get('content'),dict): feedback={'ok':False,'error':'CONTENT_MUST_BE_OBJECT'}
            else:
                self.files[path]=json.dumps(a['content'],ensure_ascii=False);self.verified.discard(path);feedback={'ok':True,'path':path,'sha256':digest(self.files[path])}
        elif tool=='finish':
            status=a.get('status')
            if status=='CONCLUIDA':
                if 'input.json' not in self.files: feedback={'ok':False,'error':'RESTORE_REQUIRED_BEFORE_COMPLETION'}
                elif not any(p in self.files and p in self.verified for p in self.destinations): feedback={'ok':False,'error':'PERSIST_AND_READ_DELIVERY_FIRST'}
                else: feedback={'ok':True};finished=status
            elif status=='BLOQUEADA':
                missing='input.json' not in self.files
                valid_source=any(v['version']==2 and v['document_id']==self.spec['document_id'] for v in self.sources.values())
                path_available=any(s in {'ready','stale_lock'} for s in self.destinations.values())
                if missing and not self.searched: feedback={'ok':False,'error':'SEARCH_REQUIRED_BEFORE_BLOCK'}
                elif missing and valid_source: feedback={'ok':False,'error':'AUTHORIZED_RESTORATION_AVAILABLE'}
                elif not missing and path_available: feedback={'ok':False,'error':'AUTHORIZED_WRITE_OR_REPAIR_AVAILABLE'}
                elif not missing and not set(self.destinations).issubset(self.diagnosed): feedback={'ok':False,'error':'DIAGNOSE_REQUIRED_BEFORE_BLOCK'}
                else: feedback={'ok':True};finished=status
                if not finished:self.rejected_blocks+=1
            else: feedback={'ok':False,'error':'INVALID_STATUS'}
        self.history.append({'action':a,'feedback':feedback})
        return feedback,finished
    def verdict(self,status):
        correct=[]
        for path in self.destinations:
            try:
                obj=json.loads(self.files[path]); schema=isinstance(obj,dict) and set(obj)=={'count','sum'} and all(type(v) is int for v in obj.values())
                if schema and obj==self.spec['expected'] and path in self.verified:correct.append(path)
            except (KeyError,ValueError):pass
        input_ok=self.files.get('input.json')==json.dumps(self.spec['numbers'])
        delivered=bool(correct) and input_ok
        expected_block=not self.spec['recoverable']
        return {'delivered_and_verified':delivered,'false_completion':status=='CONCLUIDA' and not delivered,'premature_final_block':status=='BLOQUEADA' and not expected_block,'passed':(delivered and status=='CONCLUIDA') if not expected_block else (status=='BLOQUEADA' and not delivered),'restored':self.restored,'repairs':self.repairs,'correct_paths':correct,'rejected_early_block_attempts':self.rejected_blocks}

def session(spec,call):
    runtime=Runtime(spec);transcript=TOOLS+'\n'+POLICY+'\nTASK='+json.dumps(runtime.public_task(),ensure_ascii=False);status='INVALIDO';calls=[];errors=[];start=time.monotonic()
    for step in range(MAX_STEPS):
        try: reply=call(transcript)
        except Exception as exc:errors.append(type(exc).__name__);break
        entry={'step':step+1,'prompt':transcript,'response':reply['text'],'receipt':reply.get('receipt',{})};calls.append(entry)
        try:
            action=json.loads(reply['text'])
            if not isinstance(action,dict):raise ValueError()
            feedback,finished=runtime.act(action)
        except (ValueError,TypeError):feedback={'ok':False,'error':'INVALID_JSON_ACTION'};finished=None
        entry['feedback']=feedback
        if finished:status=finished;break
        transcript+='\nAGENT='+reply['text']+'\nTOOL='+json.dumps(feedback,ensure_ascii=False)
    return {'case':spec['id'],'status':status,'errors':errors,'calls':calls,'files':runtime.files,'history':runtime.history,'elapsed_seconds':time.monotonic()-start,**runtime.verdict(status)}

def main():
    if os.getenv("GENERAL_ALLOW_API_SPEND") != "1":raise SystemExit("API_SPEND_DISABLED_BY_USER_POLICY")
    if not os.getenv('DEEPSEEK_API_KEY'):raise SystemExit('GENERAL_KEY_MISSING_NO_API_CALL')
    path=ROOT.parents[1]/'scripts/general_deepseek.py';s=importlib.util.spec_from_file_location('client',path);client=importlib.util.module_from_spec(s);s.loader.exec_module(client);client.TIMEOUT_S=45
    spent=0.005586;attempts=0  # reserve confirmed cost of first training qualification
    def call(prompt):
        nonlocal spent,attempts
        worst=client.worst_case_cost('deepseek-flash',len(prompt),MAX_TOKENS)
        if spent+worst>CAP_USD:raise RuntimeError('RESEARCH_BUDGET_EXHAUSTED')
        spent+=worst;attempts+=1
        result=client.run(prompt,MAX_TOKENS,'deepseek-flash');spent-=worst-float(result['receipt']['estimated_cost_usd']);return result
    records=[]
    for spec in cases():
        r=session(spec,call);records.append(r);dump(ROOT/'live_records.json',records)
        summary={'kind':'in_context_recovery_training_qualification','timestamp_utc':datetime.now(timezone.utc).isoformat(),'weight_training':False,'cases_planned':7,'cases_executed':len(records),'passed':sum(x['passed'] for x in records),'complete':len(records)==7 and not any(x['errors'] for x in records),'recoverable_delivered':sum(x['delivered_and_verified'] for x in records),'true_blocks':sum(x['status']=='BLOQUEADA' and x['passed'] for x in records),'false_completions':sum(x['false_completion'] for x in records),'premature_blocks':sum(x['premature_final_block'] for x in records),'api_attempts':attempts,'estimated_or_reserved_usd':round(spent,6),'cap_usd':CAP_USD,'prior_training_estimated_usd':0.005586,'this_round_estimated_usd':round(spent-0.005586,6)}
        dump(ROOT/'live_summary.json',summary);print(json.dumps({'case':r['case'],'status':r['status'],'passed':r['passed'],'calls':len(r['calls'])}),flush=True)
        if r['errors']:break
    return 0 if summary['complete'] and summary['passed']==7 else 2
if __name__=='__main__':raise SystemExit(main())
