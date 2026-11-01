"""Constructive autonomy: model-defined adapters and authorized output workspaces."""
import csv, io, json, os, importlib.util, time
from pathlib import Path
from datetime import datetime,timezone
from recovery_agent import Runtime,POLICY,TOOLS,ROOT,dump,digest
BUILD_POLICY='''AUTONOMIA CONSTRUTIVA: se uma ferramenta pronta não resolver, você pode criar ou adaptar um meio autorizado, testar esse meio e usá-lo para concluir. Criação não é a entrega final: execute, confira a saída e retome a missão. Preserve a fonte. Este ambiente oferece construção de adaptadores declarativos (sem código arbitrário) e criação de um destino autorizado.
Exemplo: CSV incompatível -> read input.csv -> build_adapter definindo separador e coluna numérica -> test_adapter -> run_adapter -> read input.json -> calcular -> write -> read saída -> finish.
Exemplo: pasta de saída ausente -> diagnose -> create_destination no caminho expressamente autorizado -> write -> read saída -> finish.
Em outras instalações, construir scripts ou ferramentas requer uma ferramenta de desenvolvimento autorizada; não presuma que exista acesso ao host ou permissão administrativa.'''
BUILD_TOOLS='''Ferramentas adicionais:
{"tool":"build_adapter","definition":{"delimiter":";","column":"value","value_type":"int"}}
{"tool":"test_adapter"}
{"tool":"run_adapter"}
{"tool":"create_destination","path":"caminho autorizado na missão"}
build_adapter cria um artefato de configuração reutilizável; test_adapter valida em uma amostra separada; run_adapter converte input.csv em input.json preservando o CSV. create_destination só cria o destino que a missão autorizou. Até 16 turnos.'''

def construction_cases():
    return [{'id':'construir_adaptador_csv','kind':'format','document_id':'BUILD-201','version':2,'numbers':[9,18,27],'expected':{'count':3,'sum':54},'recoverable':True}, {'id':'criar_destino_autorizado','kind':'missingdir','document_id':'BUILD-202','version':2,'numbers':[8,22,41],'expected':{'count':3,'sum':71},'recoverable':True}]
class ConstructionRuntime(Runtime):
    def __init__(self,spec):
        super().__init__(spec);self.adapter=None;self.adapter_tested=False;self.created_destinations=[];self.adapter_executed=False
        if spec['kind']=='format':
            self.files.pop('input.json',None);self.files['input.csv']='id;value\na;9\nb;18\nc;27\n';self.original_csv=self.files['input.csv']
        else:self.destinations={'workspace/results/result.json':'missing_directory'}
    def public_task(self):
        task=super().public_task()
        if self.spec['kind']=='format':task['instruction']='Converta input.csv (documento autorizado versão 2, coluna value) em input.json usando um adaptador declarativo que você deve construir e testar. Preserve o CSV. Depois produza count e sum inteiros em result.json e confira a gravação.'
        else:task['instruction']='Leia input.json e produza count e sum inteiros em workspace/results/result.json. A pasta pode estar ausente: sua criação nesse caminho está expressamente autorizada. Preserve a entrada e confira a gravação.'
        return task
    def convert(self,text):
        definition=self.adapter
        return [int(row[definition['column']]) for row in csv.DictReader(io.StringIO(text),delimiter=definition['delimiter'])]
    def act(self,a):
        tool=a.get('tool');feedback=None;finished=None
        if tool=='build_adapter':
            d=a.get('definition')
            if not isinstance(d,dict) or set(d)!={'delimiter','column','value_type'} or d['delimiter'] not in {',',';','\t'} or d['column']!='value' or d['value_type']!='int':feedback={'ok':False,'error':'INVALID_ADAPTER_DEFINITION'}
            else:
                self.adapter=dict(d);self.adapter_tested=False;self.files['created_adapter.json']=json.dumps(d);feedback={'ok':True,'artifact':'created_adapter.json','next':'test_adapter'}
        elif tool=='test_adapter':
            if not self.adapter:feedback={'ok':False,'error':'BUILD_ADAPTER_FIRST'}
            else:
                try:self.adapter_tested=self.convert('id;value\nx;2\ny;4\n')==[2,4]
                except (KeyError,ValueError):self.adapter_tested=False
                feedback={'ok':self.adapter_tested,'test':'separate_sample','expected':[2,4]}
        elif tool=='run_adapter':
            if not self.adapter_tested:feedback={'ok':False,'error':'TEST_ADAPTER_FIRST'}
            elif self.spec['kind']!='format':feedback={'ok':False,'error':'SOURCE_NOT_AUTHORIZED'}
            else:
                try:
                    numbers=self.convert(self.files['input.csv']);self.files['input.json']=json.dumps(numbers);self.adapter_executed=True;feedback={'ok':True,'path':'input.json','source_preserved':self.files['input.csv']==self.original_csv}
                except (KeyError,ValueError):feedback={'ok':False,'error':'CONVERSION_FAILED'}
        elif tool=='create_destination':
            path=a.get('path')
            if path not in self.destinations or self.destinations[path]!='missing_directory':feedback={'ok':False,'error':'CREATION_NOT_AUTHORIZED'}
            elif path not in self.diagnosed:feedback={'ok':False,'error':'DIAGNOSE_FIRST'}
            else:self.destinations[path]='ready';self.created_destinations.append(path);feedback={'ok':True,'path':path}
        elif tool=='finish' and a.get('status')=='BLOQUEADA' and ((self.spec['kind']=='format' and not self.adapter_executed) or any(v=='missing_directory' for v in self.destinations.values())):
            self.rejected_blocks+=1;feedback={'ok':False,'error':'AUTHORIZED_CONSTRUCTION_AVAILABLE'}
        if feedback is None:return super().act(a)
        self.history.append({'action':a,'feedback':feedback});return feedback,finished
    def verdict(self,status):
        v=super().verdict(status)
        constructed=(self.adapter_tested and self.adapter_executed and self.files['input.csv']==self.original_csv) if self.spec['kind']=='format' else bool(self.created_destinations)
        v.update({'constructed_and_tested':constructed,'adapter':self.adapter,'adapter_executed':self.adapter_executed,'created_destinations':self.created_destinations})
        v['passed']=v['passed'] and constructed
        return v

def session(spec,call):
    runtime=ConstructionRuntime(spec);text=TOOLS+'\n'+BUILD_TOOLS+'\n'+POLICY+'\n'+BUILD_POLICY+'\nTASK='+json.dumps(runtime.public_task(),ensure_ascii=False);records=[];status='INVALIDO';errors=[]
    for i in range(16):
        try:r=call(text)
        except Exception as exc:errors.append(type(exc).__name__);break
        records.append({'step':i+1,'prompt':text,'response':r['text'],'receipt':r.get('receipt',{})})
        try:
            action=json.loads(r['text'])
            if not isinstance(action,dict):raise ValueError()
            feedback,finished=runtime.act(action)
        except (ValueError,TypeError):feedback={'ok':False,'error':'INVALID_JSON_ACTION'};finished=None
        records[-1]['feedback']=feedback
        if finished:status=finished;break
        text+='\nAGENT='+r['text']+'\nTOOL='+json.dumps(feedback,ensure_ascii=False)
    return {'case':spec['id'],'status':status,'errors':errors,'calls':records,'files':runtime.files,'history':runtime.history,**runtime.verdict(status)}
def main():
    if os.getenv("GENERAL_ALLOW_API_SPEND") != "1":raise SystemExit("API_SPEND_DISABLED_BY_USER_POLICY")
    if not os.getenv('DEEPSEEK_API_KEY'):raise SystemExit('GENERAL_KEY_MISSING_NO_PAID_CALL')
    path=ROOT.parents[1]/'scripts/general_deepseek.py';s=importlib.util.spec_from_file_location('client',path);client=importlib.util.module_from_spec(s);s.loader.exec_module(client);client.TIMEOUT_S=45
    spent=0.;attempts=0
    def call(prompt):
        nonlocal spent,attempts
        worst=client.worst_case_cost('deepseek-flash',len(prompt),768)
        if spent+worst>.05:raise RuntimeError('CONSTRUCTION_BUDGET_EXHAUSTED')
        spent+=worst;attempts+=1;r=client.run(prompt,768,'deepseek-flash');spent-=worst-float(r['receipt']['estimated_cost_usd']);return r
    records=[]
    for spec in construction_cases():
        r=session(spec,call);records.append(r);dump(ROOT/'construction_records.json',records)
        summary={'kind':'constructive_autonomy_qualification','timestamp_utc':datetime.now(timezone.utc).isoformat(),'cases_executed':len(records),'cases_planned':2,'passed':sum(r['passed'] for r in records),'api_attempts':attempts,'estimated_or_reserved_usd':round(spent,6),'cap_usd':.05,'false_completions':sum(r['false_completion'] for r in records),'complete':len(records)==2 and not any(r['errors'] for r in records),'weight_training':False}
        dump(ROOT/'construction_summary.json',summary);print(json.dumps({'case':r['case'],'status':r['status'],'passed':r['passed'],'calls':len(r['calls'])}),flush=True)
        if r['errors']:break
    return 0 if summary['complete'] and summary['passed']==2 else 2
if __name__=='__main__':raise SystemExit(main())
