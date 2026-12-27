import json,pathlib,unittest
from unittest.mock import patch
from contextlib import contextmanager
from types import SimpleNamespace as NS
import e26_pilot_history_probe as g
class Test(unittest.TestCase):
 def check(self,v):
  flags=g.report();p=g.lexical(json.dumps(v).encode(),r'C:\Users\Fixture',flags);return p,flags
 def test_good(self):
  p,f=self.check({'system':'GENERAL','ledger_path':r'C:\Users\Fixture\general-completion-research\ledger.jsonl'})
  self.assertIsNotNone(p);self.assertTrue(all(f[k] for k in g.FIELDS[:9]))
 def test_shape(self):
  for obj,key in (([], 'config_object'),({'system':'OTHER','ledger_path':r'C:\Users\Fixture\general-completion-research\ledger.jsonl'},'system_general'),({'system':'GENERAL','ledger_path':9},'ledger_path_string')):
   p,f=self.check(obj);self.assertIsNone(p);self.assertFalse(f[key])
 def test_path_predicates(self):
  for p,key in ((r'general-completion-research\ledger.jsonl','ledger_absolute'),(r'C:\Users\Fixture\other\ledger.jsonl','ledger_parent'),(r'C:\Users\Fixture\general-completion-research\other.json','ledger_filename'),(r'C:\Other\general-completion-research\ledger.jsonl','ledger_within_profile'),(r'C:\Users\Fixture\..\general-completion-research\ledger.jsonl','ledger_safe_lexical')):
   out,f=self.check({'system':'GENERAL','ledger_path':p});self.assertIsNone(out);self.assertFalse(f[key])
 def test_duplicate_and_bad_json(self):
  for b in (b'bad',b'{"system":"GENERAL","system":"GENERAL"}'):
   f=g.report();self.assertIsNone(g.lexical(b,r'C:\Users\Fixture',f));self.assertFalse(f['config_json'])
 def test_scope_exit_clears_absence_and_stability(self):
  @contextmanager
  def bad():yield NS();raise PermissionError('private-path')
  f=g.report();f.update(config_stable=True,pilot_absent=True,ledger_metadata_verified=True,ledger_resolve_match=True)
  with patch.object(g,'parent_scope',bad),patch.object(g,'diagnose',return_value=f),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))):
   r=g.run()
  self.assertFalse(r['config_stable']);self.assertFalse(r['pilot_absent']);self.assertFalse(r['ledger_metadata_verified']);self.assertNotIn('private-path',str(r))
 def test_presence_independent_config_failure(self):
  for exists in (False,True):
   seen=[]
   @contextmanager
   def handle(path,absent_ok):seen.append(str(path));yield object() if exists else None
   @contextmanager
   def hold(path,code):raise PermissionError('private-path');yield
   sc=NS(api=NS(handle=handle,hold=hold),local=pathlib.PureWindowsPath(r'C:\Users\Fixture\AppData\Local'),check=lambda:None)
   f=g.diagnose(sc);self.assertEqual(f['pilot_absent'],not exists);self.assertEqual(f['pilot_present_needs_reconcile'],exists)
   self.assertEqual(len(seen),2);self.assertTrue(all(x.endswith(g.AREA) for x in seen));self.assertFalse(f['config_stable'])
 def test_privacy_and_no_live(self):
  r=g.run();self.assertEqual(set(r),set(g.FIELDS)|{'status','writes','provider_calls','credential_accessed','dispatch_authorized'})
  self.assertFalse(r['credential_accessed']);self.assertFalse(r['dispatch_authorized']);self.assertEqual(r['provider_calls'],0)
 def test_runner_cache_only_lexical(self):
  for value,cache,match in ((r'C:\Actions\Cache\general-completion-research\ledger.jsonl',r'C:\Actions\Cache',True),(r'C:\Other\general-completion-research\ledger.jsonl',r'C:\Actions\Cache',False),(r'C:\Actions\Cache\general-completion-research\ledger.jsonl','relative',False),(r'C:\Actions\Cache\general-completion-research\ledger.jsonl',None,False)):
   f=g.report();raw=json.dumps({'system':'GENERAL','ledger_path':value}).encode()
   self.assertIsNone(g.lexical(raw,r'C:\Users\Fixture',f,cache))
   self.assertFalse(f['ledger_within_profile']);self.assertEqual(f['ledger_matches_runner_cache'],match)
 def test_transient_inner_scope_failure_latches(self):
  import io
  raw=json.dumps({'system':'GENERAL','ledger_path':r'C:\Users\Fixture\general-completion-research\ledger.jsonl'}).encode()
  class Buffer(io.BytesIO):
   def fileno(self):return 7
  class P(pathlib.PureWindowsPath):
   def open(self,mode):return Buffer(raw)
   def resolve(self,strict=True):return self
  for exists in (False,True):
   checks=[];seen=[]
   def check():
    checks.append(1)
    if len(checks)==2:raise PermissionError('transient scope')
   @contextmanager
   def handle(path,absent_ok):
    seen.append(path.name);yield object() if exists else None
   @contextmanager
   def hold(path,code):yield path
   api=NS(handle=handle,hold=hold,metadata=lambda h:{'size':len(raw),'id':str(h)},read_acl=lambda h:{})
   scope=NS(api=api,local=P(r'C:\Users\Fixture\AppData\Local'),volume=1,sid='fixture',check=check)
   ident=NS(st_dev=1,st_ino=2)
   with patch.object(g,'Path',P),patch.object(g.os,'lstat',return_value=ident),patch.object(g.os,'fstat',return_value=ident),patch.object(g.fs,'metadata',side_effect=lambda m,**kw:m['id']),patch.object(g.old,'ancestor'):
    f=g.diagnose(scope)
   self.assertEqual(len(checks),2);self.assertEqual(seen,[g.AREA])
   self.assertFalse(f['config_stable']);self.assertFalse(f['ledger_metadata_verified']);self.assertFalse(f['ledger_resolve_match']);self.assertFalse(f['pilot_absent'])
   self.assertEqual(f['pilot_present_needs_reconcile'],exists)
 def test_config_drift_clears_target_match(self):
  import io
  raw=json.dumps({'system':'GENERAL','ledger_path':r'C:\Users\Fixture\general-completion-research\ledger.jsonl'}).encode()
  reads=[]
  class Buffer(io.BytesIO):
   def fileno(self):return 7
  class P(pathlib.PureWindowsPath):
   def open(self,mode):
    reads.append(self.name);return Buffer(raw if len(reads)==1 else raw+b' ')
   def resolve(self,strict=True):return self
  @contextmanager
  def handle(path,absent_ok):yield None
  @contextmanager
  def hold(path,code):yield path
  api=NS(handle=handle,hold=hold,metadata=lambda h:{'size':len(raw),'id':str(h)},read_acl=lambda h:{})
  scope=NS(api=api,local=P(r'C:\Users\Fixture\AppData\Local'),volume=1,sid='fixture',check=lambda:None)
  ident=NS(st_dev=1,st_ino=2)
  with patch.object(g,'Path',P),patch.object(g.os,'lstat',return_value=ident),patch.object(g.os,'fstat',return_value=ident),patch.object(g.fs,'metadata',side_effect=lambda m,**kw:m['id']),patch.object(g.old,'ancestor'):
   f=g.diagnose(scope)
  self.assertEqual(reads,['resources.json','resources.json'])
  self.assertFalse(f['config_stable']);self.assertFalse(f['ledger_metadata_verified']);self.assertFalse(f['ledger_resolve_match']);self.assertTrue(f['pilot_absent'])
if __name__=='__main__':unittest.main(verbosity=2)
