import sys,types,hashlib,unittest,os,json,textwrap
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from core.ring9_runtime import ROLES
from scripts.general35_ring9_windows import canonical
from scripts import general35_retention_lab as op
from scripts import general35_retention_windows as host
from scripts import general35_retention_actor_cli as cli
ROOT=Path(__file__).resolve().parents[1]
raw=(ROOT/'.github/workflows/general35-p2-retention-lab.yml').read_text(encoding='utf-8')
class Tests(unittest.TestCase):
 def test_actual_linux_entry_refuses(self):
  with patch.dict(os.environ,{},clear=True):self.assertEqual(op.launch(),1)
  self.assertEqual(op.STAGE,'ENVIRONMENT')
 def test_time_gate_before_actor_or_credential(self):
  from datetime import timedelta
  flags=SimpleNamespace(isolated=True,dont_write_bytecode=True)
  env=dict(op.EXPECTED,GITHUB_SHA='a'*40,GITHUB_RUN_ID='1',PGHOST='fixture',PGPASSWORD='fixture')
  with patch.object(op.sys,'platform','win32'),patch.object(op.sys,'flags',flags),patch.dict(os.environ,env,clear=True),patch.object(op,'now',return_value=op.r.NOT_BEFORE-timedelta(seconds=1)),patch.object(op,'WindowsD2Ring',side_effect=AssertionError('no actor')) as actor,patch.object(op,'connect_host',side_effect=AssertionError('no connection')) as conn:
   self.assertEqual(op.launch(),1);self.assertEqual(op.STAGE,'TIME_GATE');self.assertIn('PGHOST',os.environ)
   actor.assert_not_called();conn.assert_not_called()
 def test_cli_invalid_mode_refuses(self):
  with self.assertRaises(PermissionError):cli.main('wrong','general','/fake')
 def test_exact_9_d2_inventory_channels(self):
  ch=host.WindowsD2Ring.__new__(host.WindowsD2Ring);ch.ready={r:{"role":r,"actor":"new35-"+format(i+1,"032x"),"public":format(i+1,"064x"),"uid":100+i,"gid":200+i} for i,r in enumerate(ROLES)}
  ch.pids=set(range(10,19));ch.env={};ch.exe="wsl.exe";ch.app="/mnt/c/public";ch.d2_actor=ch.app+"/scripts/general35_retention_actor_cli.py"
  calls=[]
  def process(cmd,**kw):
   role=cmd[-2];calls.append(role);self.assertEqual(cmd[-3],"d2-inventory")
   self.assertEqual(cmd[cmd.index("--user")+1],host.ACCOUNTS[role])
   self.assertEqual(kw["input"],b"")
   return SimpleNamespace(stderr=b"",stdout=canonical({**ch.ready[role],"pid":1000+ROLES.index(role)})+b"\n")
  with patch.object(host.subprocess,'run',side_effect=process):
   self.assertEqual(ch.d2_inventory(),ch.ready);self.assertEqual(calls,list(ROLES))
   with self.assertRaises(PermissionError):ch.d2_inventory()
  self.assertEqual(hashlib.sha256((ROOT/'scripts/general35_retention_actor_cli.py').read_bytes()).hexdigest(),host.D2_CLI_PIN)
 def test_workflow_package_pins_and_sanitized_result(self):
  self.assertEqual(raw.count('workflow_dispatch:'),1)
  for k in ('push:','schedule:','pull_request:','workflow_call:'):self.assertNotIn(k,raw)
  ns={'__name__':'fixture'};exec(compile(textwrap.dedent(raw.split('        run: |\n')[1]),'<workflow>','exec'),ns)
  files=ns['FILES'];self.assertEqual(len(files),65);self.assertEqual(len(set(files)),65)
  base=Path(os.environ.get('D2_TEST_BASE',str(ROOT)))
  actual=hashlib.sha256(b''.join(hashlib.sha256((ROOT/f if (ROOT/f).is_file() else base/f).read_bytes()).digest() for f in files)).hexdigest()
  self.assertEqual(actual,ns['PIN'])
  result={'status':'P2_D2_TECHNICAL_RETENTION_READBACK_MATCH','generation':2,**op.r.D2_DELTA,
          'retention_assessments':9,'memory_backed_retention_proven':True,'unaided_recall_proven':False,
          'semantic_learning_proven':False,'plugins_proven':False,'global_homologation':False,
          'signer_process_channels_verified':9,'d2_pre_post_inventory_verified':9,'baseline_gen2_receipts':231,
          'historical_gen1_receipts':77,'anchor_b':op.B_ANCHOR,'admission_c':op.C_ADMISSION,'d1_chain':op.r.D1_CHAIN,
          'd1_receipt_set':op.r.D1_RECEIPTS,'provider_calls':0,'paid_usd':0,'operational_go':False,
          'receipt_set_digest':'a'*64,'journal_chain_sha256':'b'*64}
  self.assertEqual(ns['validate'](result),result)
  for altered in (dict(result,operational_go=True),dict(result,d1_chain='0'*64),dict(result,receipts=36.0),dict(result,private='x')):
   with self.assertRaises(PermissionError):ns['validate'](altered)
  self.assertEqual(ns['parse'](SimpleNamespace(returncode=1,stdout=b'P2_D2_STOP ADMISSION RECONCILE_READ_ONLY\n',stderr=b'')),(None,'ADMISSION'))
  self.assertEqual(ns['parse'](SimpleNamespace(returncode=1,stdout=b'private',stderr=b'')),(None,'CHILD_STOP'))
if __name__=='__main__':unittest.main(verbosity=2)
