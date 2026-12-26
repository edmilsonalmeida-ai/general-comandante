"""Offline D1 launcher tests only; no Windows, WSL, PG, credentials or provider."""
import ast,copy,hashlib,json,os,re,subprocess,sys,textwrap,unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from core import p2_delivery35 as delivery
from core.p2_coordinator35 import stable_snapshot
from core.ring9_runtime import ROLES,digest
from scripts import general35_p2_cycle1_lab as op
from scripts import general35_p2_windows as adapter
from scripts.general35_ring9_windows import canonical
from test_p2_delivery35 import cycle,baseline_fixture

ROOT=Path(__file__).resolve().parents[1]
SUMMARY={"status":"P2_TECHNICAL_CYCLE1_READBACK_MATCH","generation":2,**delivery.DELTA,
         "assessments":18,"receipt_set_digest":"a"*64,"retention_proven":False,
         "semantic_learning_proven":False,"plugins_proven":False,"global_homologation":False}
FINAL={**SUMMARY,"journal_chain_sha256":"b"*64,"signer_process_channels_verified":9,
       "p2_pre_post_inventory_verified":9,"baseline_gen2_receipts":162,"historical_gen1_receipts":77,
       "anchor_b":op.B_ANCHOR,"admission_c":op.C_ADMISSION,"provider_calls":0,"paid_usd":0,"operational_go":False}

class OperatorTests(unittest.TestCase):
    def test_entrypoint_nonwindows_refused(self):
        p=subprocess.run([sys.executable,"-I","-B","-c",
                          "import sys;sys.path.insert(0,sys.argv[1]);from scripts.general35_p2_cycle1_lab import launch;sys.exit(launch())",
                          str(ROOT)],capture_output=True,timeout=10)
        self.assertEqual(p.returncode,1)
        self.assertEqual(p.stdout,b"P2_D1_STOP ENVIRONMENT RECONCILE_READ_ONLY\n")
        self.assertEqual(p.stderr,b"")
    def test_lease_binds_same_pid_and_exact_lock(self):
        conn=Mock(autocommit=True)
        conn.execute.side_effect=lambda q:SimpleNamespace(fetchone=lambda:(11,True) if q==op.SESSION_IDENTITY else (True,))
        lease=op.lease_callback(conn,11)
        self.assertTrue(lease())
        self.assertFalse(op.lease_callback(conn,12)())
        conn.execute.side_effect=RuntimeError("private")
        self.assertFalse(lease())
    def test_stable_snapshot_preserves_duplicate_and_mutation(self):
        d=baseline_fixture(cycle());rev={**d,**{k:list(reversed(d[k])) for k in delivery.BASE}}
        self.assertEqual(stable_snapshot(d),stable_snapshot(rev))
        altered=copy.deepcopy(d);altered["receipts"][0]["fixture"]=False
        self.assertNotEqual(stable_snapshot(d),stable_snapshot(altered))
        dup=copy.deepcopy(d);dup["receipts"][-1]=dup["receipts"][0]
        self.assertEqual(len(stable_snapshot(dup)["receipts"]),162)
        with self.assertRaises(PermissionError):delivery._index("receipts",stable_snapshot(dup)["receipts"])
    def run_case(self,*,invalid_c=False,target=False,lease_lost=False,changed=False,coordinate_fail=False):
        initial=cycle();before=baseline_fixture(initial);pin=digest(sorted(before["receipts"],key=lambda r:r["receipt_id"]))
        reverse={**before,**{k:list(reversed(before[k])) for k in delivery.BASE}}
        if changed:reverse=copy.deepcopy(reverse);reverse["receipts"][0]["fixture"]=False
        conn=Mock(autocommit=True)
        n=[0]
        def execute(q):
            if q==op.SESSION_IDENTITY:return SimpleNamespace(fetchone=lambda:(100,True))
            n[0]+=1
            return SimpleNamespace(fetchone=lambda:(not(lease_lost and n[0]>=3),))
        conn.execute.side_effect=execute
        path=Path("/synthetic-only")/op.journal.FILENAME
        active=Mock();active.retained=("id",op.B_ANCHOR,("0"*64 if invalid_c else op.C_ADMISSION))
        active.retained_names.return_value={op.store.ADMISSION}
        if target:active.api.absent.side_effect=PermissionError("existing")
        @contextmanager
        def area(*,anchor,admission):
            self.assertEqual((anchor,admission),(op.B_ANCHOR,op.C_ADMISSION))
            yield path
        channels=Mock();pins={r:{"synthetic":True} for r in ROLES};channels.p2_inventory.return_value=pins
        inspect={"status":"COMPLETE","claimed":69,"settled":69,"issued":18,"pending":False,"chain":"b"*64}
        with patch.object(delivery,"BASE_RECEIPTS",pin),patch.object(op,"exclusive"),patch.object(op,"binding",return_value=(Mock(),initial.ring)),patch.object(op,"HostReadback",return_value=Mock(side_effect=[before,reverse])),patch.object(op.journal,"windows_area",area),patch.object(op.store,"bound_store",return_value=active),patch.object(op.journal.Journal,"create",return_value=Mock()) as create,patch.object(op,"coordinate",return_value=SUMMARY,side_effect=PermissionError("uncertain") if coordinate_fail else None) as coord,patch.object(op.journal,"inspect",return_value=inspect):
            if invalid_c or target or lease_lost or changed or coordinate_fail:
                with self.assertRaises(PermissionError):op.run_cycle(conn,channels,pins)
                self.assertEqual(create.call_count,int(coordinate_fail))
                self.assertEqual(coord.call_count,int(coordinate_fail))
            else:
                r=op.run_cycle(conn,channels,pins);self.assertEqual(r,FINAL)
                create.assert_called_once();coord.assert_called_once()
                self.assertEqual(active.api.absent.call_count,4)
                self.assertEqual(create.call_args.args[2],stable_snapshot(before))
    def test_happy_path_single_create_and_failures_before_effect(self):
        self.run_case()
        for arg in ("invalid_c","target","lease_lost","changed","coordinate_fail"):
            with self.subTest(arg=arg):self.run_case(**{arg:True})
    def test_summary_refuses_false_claims(self):
        self.assertEqual(op.verified_summary(SUMMARY),SUMMARY)
        for altered in (dict(SUMMARY,retention_proven=True),dict(SUMMARY,receipts=69.0),dict(SUMMARY,secret="x")):
            with self.assertRaises(PermissionError):op.verified_summary(altered)

class AdapterTests(unittest.TestCase):
    def test_p2_inventory_exact_nine_accounts_and_fresh_pid(self):
        channel=adapter.WindowsP2Ring.__new__(adapter.WindowsP2Ring)
        channel.ready={r:{"role":r,"actor":"new35-"+format(i+1,"032x"),"public":format(i+1,"064x"),"uid":100+i,"gid":200+i} for i,r in enumerate(ROLES)}
        channel.pids=set(range(10,19));channel.env={};channel.exe="wsl.exe";channel.app="/mnt/c/public";channel.p2_actor=channel.app+"/scripts/general35_p2_actor_cli.py"
        calls=[]
        def process(cmd,**kw):
            role=cmd[-2];calls.append(role)
            self.assertEqual(cmd[-3],"p2-inventory")
            self.assertEqual(cmd[cmd.index("--user")+1],adapter.ACCOUNTS[role])
            self.assertEqual(kw["input"],b"")
            return SimpleNamespace(stderr=b"",stdout=canonical({**channel.ready[role],"pid":1000+ROLES.index(role)})+b"\n")
        with patch.object(adapter.subprocess,"run",side_effect=process):
            self.assertEqual(channel.p2_inventory(),channel.ready)
            self.assertEqual(calls,list(ROLES))
            with self.assertRaises(PermissionError):channel.p2_inventory()
        self.assertEqual(hashlib.sha256((ROOT/"scripts/general35_p2_actor_cli.py").read_bytes()).hexdigest(),adapter.P2_CLI_PIN)

class WorkflowTests(unittest.TestCase):
    def test_exact_package_and_safe_result(self):
        raw=(ROOT/".github/workflows/general35-p2-cycle1-lab.yml").read_text()
        self.assertEqual(raw.count("workflow_dispatch:"),1)
        for trigger in ("push:","schedule:","pull_request:","workflow_call:"):self.assertNotIn(trigger,raw)
        self.assertIn("environment: lab",raw);self.assertIn("github.run_attempt == '1'",raw)
        ns={"__name__":"fixture"}
        exec(compile(textwrap.dedent(raw.split("        run: |\n")[1]),"<workflow>","exec"),ns)
        files=ns["FILES"]
        self.assertEqual(len(files),57);self.assertEqual(len(set(files)),57)
        self.assertEqual(hashlib.sha256(b"".join(hashlib.sha256((ROOT/p).read_bytes()).digest() for p in files)).hexdigest(),ns["PIN"])
        self.assertEqual(ns["validate"](FINAL),FINAL)
        for altered in (dict(FINAL,provider_calls=1),dict(FINAL,admission_c="0"*64),dict(FINAL,paid_usd=False),dict(FINAL,raw="private")):
            with self.assertRaises(PermissionError):ns["validate"](altered)
        self.assertEqual(ns["parse"](SimpleNamespace(returncode=1,stdout=b"P2_D1_STOP ADMISSION RECONCILE_READ_ONLY\r\n",stderr=b"")),(None,"ADMISSION"))
        self.assertEqual(ns["parse"](SimpleNamespace(returncode=1,stdout=b"secret-path",stderr=b"private")),(None,"CHILD_STOP"))
        self.assertEqual(ns["parse"](SimpleNamespace(returncode=0,stdout=json.dumps(FINAL).encode(),stderr=b"")),(FINAL,None))
if __name__=="__main__":unittest.main()
