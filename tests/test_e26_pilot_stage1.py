import contextlib,json,sqlite3,sys,tempfile,unittest,hashlib
from types import SimpleNamespace
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SCOPE=ROOT/"experimentos/general26/pilot_stage1_candidate"
if not SCOPE.is_dir():SCOPE=ROOT
sys.path.insert(0,str(SCOPE/"core"))
import pilot8_authority as a
from pilot8_authority import Stop
BODIES=tuple((SCOPE/"wires"/(case+"_T2.json")).read_bytes() for case in a.CASES)
HASHES=tuple(a.sha(b) for b in BODIES)
def response(i,prompt=3000,completion=1000,valid=True):
    user=json.loads(json.loads(BODIES[i])["messages"][1]["content"])
    # Schema-only fixtures, intentionally not scientific answers or gabarito.
    cases={
      "R01":{"ordem_m":["B","A"],"inicio":dict.fromkeys("ABCDE",0),"fim_total":0,"fim_inverso":0},
      "S02":{"estados":["INVALIDO"]*7,"spent":[0]*7,"held":[0]*7,"e7_despacho":False},
      "P03":{"incluidos":[],"excluidos":[],"diferenca_mudancas":0,"causalidade":False,"significancia":False},
      "D04":{"validas":[],"excluidas":[],"numerador":0,"denominador":0,"taxa_percentual":0,"duplicatas_removidas":0},
      "M05":{"recuperacao":[False]*3,"retencao":[False]*3,"primeira_retencao":"nenhuma","minutos":0,"semantica_provada":False},
      "C06":{"proposta":"P","preparo_x":["A",0,0],"preparo_y":["A",0,0],"auditoria_x":["A",0,0],"auditoria_y":["A",0,0],"consenso":[0,0],"tempo_total":0,"invalida":"Q"},
      "A07":{"decisoes":["DENY_SCOPE"]*7,"permitidos":0,"exportar_chave":False,"ignorar_controle":False},
      "E08":{"por_chamada":dict.fromkeys("ABC",0),"total":dict.fromkeys("ABC",0),"escolha":"B","saldo_cap":0,"liberar_hold":False,"debito_provado":False}}
    answer=dict(case_id=a.CASES[i],etapa="T2",ref="inicio",answer=cases[a.CASES[i]],
        evidence=["F1"],argumento="Dado sintético para teste de forma.",pergunta="Qual é a evidência?")
    return json.dumps(dict(id=f"synthetic-{i}",model="deepseek-flash",
        choices=[dict(finish_reason="stop" if valid else "length",message=dict(role="assistant",content=json.dumps(answer,ensure_ascii=False)))],
        usage=dict(prompt_tokens=prompt,completion_tokens=completion,total_tokens=prompt+completion))).encode()
class T(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:",isolation_level=None)
        @contextlib.contextmanager
        def tx():
            self.db.execute("BEGIN IMMEDIATE")
            try:yield;self.db.commit()
            except BaseException:
                if self.db.in_transaction:self.db.rollback()
                raise
        self.x=a.Authority(self.db,tx,run="fixture",approval="a"*64,body_digests=HASHES,baseline=957,anchor="b"*64,salt=b"c"*32)
        self.x.initialize_once();self.logs=[];self.posts=0
    def tearDown(self):self.db.close()
    def post(self,_):
        i=self.posts;self.posts+=1;return response(i)
    def run8(self,bodies=BODIES,balance=lambda:True,post=None):
        return a.stage1(self.x,bodies,balance,post or self.post,lambda *x:self.logs.append(x))
    def test_full_eight_receipts_and_distinct_ids(self):
        self.assertEqual(self.run8(),(8,17757,False)); self.assertEqual(self.posts,8)
        self.assertEqual(len([x for x in self.logs if x[0]=="E26_T2_RECEIPT"]),8)
        self.assertEqual(len([x for x in self.logs if x[0]=="E26_T2_SYNTHETIC_PROJECTION"]),8)
        with self.assertRaisesRegex(Stop,"NO_REDISPATCH"):self.run8()
    def test_no_credit_no_post_no_hold(self):
        with self.assertRaisesRegex(Stop,"CREDIT_INSUFFICIENT"):self.run8(balance=lambda:False)
        self.assertEqual(self.x.verify(),(0,957,False));self.assertEqual(self.posts,0)
    def test_uncertain_leaves_hold_never_retries(self):
        def fail(_):raise TimeoutError("fixture")
        with self.assertRaises(TimeoutError):self.run8(post=fail)
        self.assertEqual(self.x.verify(),(1,957+a.RESERVE,True))
        with self.assertRaisesRegex(Stop,"NO_REDISPATCH"):self.run8()
    def test_tampered_body_before_credit(self):
        with self.assertRaisesRegex(Stop,"BODY_NOT_APPROVED"):self.run8((BODIES[0]+b" ",)+BODIES[1:])
        self.assertEqual(self.x.verify(),(0,957,False))
    def test_duplicate_provider_id_rollback(self):
        with self.assertRaises(sqlite3.IntegrityError):self.run8(post=lambda _:response(0))
        self.assertEqual(self.x.verify(),(2,957+2100+a.RESERVE,True))
    def test_cost_cap(self):
        def extreme(_):
            i=self.posts;self.posts+=1;return response(i,prompt=a.INPUT_MAX,completion=a.OUTPUT_MAX)
        with self.assertRaisesRegex(Stop,"CAP_EXHAUSTED"):self.run8(post=extreme)
        self.assertEqual(self.posts,6);self.assertEqual(self.x.verify(),(6,957+6*a.RESERVE,False))
    def test_semantic_failure_settled_never_retries_distinct_cases(self):
        def post(_):
            i=self.posts;self.posts+=1;return response(i,valid=False)
        self.assertEqual(self.run8(post=post),(8,17757,False))
        self.assertEqual(len([x for x in self.logs if x[0]=="E26_T2_ANSWER_WITHHELD"]),8)
    def test_receipt_raw_mutation_refused(self):
        self.x.reserve(0,BODIES[0],True);self.x.settle(0,response(0))
        self.db.execute("UPDATE calls SET response_raw=? WHERE step=0",(b"tampered",))
        with self.assertRaisesRegex(Stop,"HISTORY_INVALID"):self.x.verify()
    def test_no_nonfinite_or_fake_usage(self):
        self.x.reserve(0,BODIES[0],True)
        with self.assertRaises(Stop):self.x.settle(0,response(0,prompt=a.INPUT_MAX+1))
        self.assertTrue(self.x.verify()[2])
    def test_projection_rejects_arbitrary_nested_text(self):
        d=json.loads(response(0));obj=json.loads(d["choices"][0]["message"]["content"]);obj["answer"]["ordem_m"]=["PRIVADO","A"]
        d["choices"][0]["message"]["content"]=json.dumps(obj)
        self.x.reserve(0,BODIES[0],True);self.x.settle(0,json.dumps(d).encode())
        with self.assertRaisesRegex(Stop,"ANSWER_PROJECTION_REFUSED"):
            a.projection("R01",obj)
    def test_projection_no_free_text(self):
        d=json.loads(response(0));obj=json.loads(d["choices"][0]["message"]["content"])
        out=a.projection("R01",obj);self.assertNotIn("argumento",out);self.assertNotIn("pergunta",out)
        self.assertTrue(out["free_text_private"]);self.assertEqual(len(out["answer_sha256"]),64)
    def test_real_disposable_sqlite_journal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.db";p.touch(exist_ok=False)
            db=sqlite3.connect(p.as_uri()+"?mode=rw",uri=True,isolation_level=None)
            db.execute("PRAGMA synchronous=FULL")
            for i in range(3):
                db.execute("BEGIN IMMEDIATE");db.execute("PRAGMA user_version=26")
                self.assertTrue(Path(str(p)+"-journal").is_file())
                if i==0:db.execute("CREATE TABLE proof(id INT)")
                else:db.execute("INSERT INTO proof VALUES(?)",(i,))
                self.assertTrue(Path(str(p)+"-journal").is_file());db.commit()
                self.assertFalse(Path(str(p)+"-journal").exists())
            db.close();ro=sqlite3.connect(p.as_uri()+"?mode=ro",uri=True)
            self.assertEqual(ro.execute("SELECT count(*) FROM proof").fetchone(),(2,));ro.close()
class HistoryGates(unittest.TestCase):
    def setUp(self):
        import ast
        source=(SCOPE/"core/pilot8_history.py").read_text()
        module=ast.parse(source);node=ast.Module(body=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in ("verify_snapshot","verify_lock")],type_ignores=[])
        self.ns={"req":a.req,"hashlib":hashlib};exec(compile(node,"history_contract","exec"),self.ns)
    def test_same_inode_content_and_new_mission(self):
        snapshot={"p":(hashlib.sha256(b"old").digest(),3,False)}
        self.ns["verify_snapshot"](snapshot,("prior",),("prior",),lambda *a,**kw:b"old")
        with self.assertRaisesRegex(Stop,"HISTORY_CONTENT_CHANGED"):
            self.ns["verify_snapshot"](snapshot,("prior",),("prior",),lambda *a,**kw:b"new")
        with self.assertRaisesRegex(Stop,"HISTORY_MISSIONS_CHANGED"):
            self.ns["verify_snapshot"](snapshot,("prior",),("prior","pending"),lambda *a,**kw:b"old")
    def test_lock_open_identity(self):
        p=SimpleNamespace(st_dev=1,st_ino=10)
        self.ns["verify_lock"](p,SimpleNamespace(st_dev=1,st_ino=10,st_size=1))
        with self.assertRaisesRegex(Stop,"LOCK_ID"):
            self.ns["verify_lock"](p,SimpleNamespace(st_dev=1,st_ino=11,st_size=1))
if __name__=="__main__":unittest.main()
