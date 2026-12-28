import json,unittest
from unittest.mock import patch
from contextlib import contextmanager
from types import SimpleNamespace as NS
import e26_cache_custody as g
class Test(unittest.TestCase):
 def test_exact_context(self):
  self.assertTrue(g.cache_pin(g.EXPECTED))
  for k,v in (('RUNNER_NAME','other'),('RUNNER_TOOL_CACHE',r'C:\Other\_tool'),('RUNNER_TEMP',r'C:\Temp'),('GITHUB_WORKSPACE',r'C:\Other\work'),('RUNNER_TOOL_CACHE',r'\\host\share'),('RUNNER_TOOL_CACHE',str(g.CACHE)+r'\..\_tool')):
   self.assertFalse(g.cache_pin(dict(g.EXPECTED,**{k:v})))
 def test_config_exact(self):
  self.assertTrue(g.config_matches(json.dumps({'system':'GENERAL','ledger_path':str(g.LEGACY),'private':'never output'}).encode()))
  for value in (r'C:\Other\general-completion-research\ledger.jsonl',str(g.LEGACY)+':ads',str(g.CACHE)+r'\..\_tool\general-completion-research\ledger.jsonl',None):
   self.assertFalse(g.config_matches(json.dumps({'system':'GENERAL','ledger_path':value}).encode()))
  self.assertFalse(g.config_matches(b'{"system":"GENERAL","system":"GENERAL"}'))
 def test_cutoff(self):
  self.assertFalse(g.legacy_clear(b''));self.assertFalse(g.legacy_clear(b'  \n'));self.assertTrue(g.legacy_clear(b'{"timestamp_utc":"2026-12-09T12:53:21Z"}'))
  for raw in (b'{"timestamp_utc":"2026-12-09T12:53:22Z"}',b'{"timestamp_utc":"2026-12-19T00:00:00Z"}',b'{"timestamp_utc":"2026-12-01T00:00:00"}',b'broken',b'{"timestamp_utc":"2026-12-01T00:00:00Z","timestamp_utc":"2026-12-01T00:00:00Z"}'):
   self.assertFalse(g.legacy_clear(raw))
 def test_pending(self):
  self.assertTrue(g.pending_clear(b'{"pending":false}'))
  for raw in (b'{"pending":true}',b'{"pending":0}',b'{"pending":"false"}',b'[]',b'bad'):
   self.assertFalse(g.pending_clear(raw))
 def test_mismatch_no_scope(self):
  def forbidden():raise AssertionError('native scope forbidden')
  with patch.object(g,'parent_scope',forbidden),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))),patch.dict(g.os.environ,dict(g.EXPECTED,RUNNER_TOOL_CACHE='other'),clear=True):
   r=g.run()
  self.assertEqual(r['status'],'CACHE_ROOT_UNVERIFIED');self.assertFalse(r['stable_custody']);self.assertFalse(r['pilot_absent'])
 def test_scope_exit_clears(self):
  @contextmanager
  def scope():yield NS();raise PermissionError('private value')
  def simulated(a,b,out,mark):out.update(stable_custody=True,pilot_absent=True,canonical_3_5_957=True)
  with patch.object(g,'parent_scope',scope),patch.object(g,'custody',simulated),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))),patch.dict(g.os.environ,g.EXPECTED,clear=True):
   r=g.run()
  self.assertEqual(r['status'],'CUSTODY_STOP_RECONCILE_READ_ONLY');self.assertFalse(r['canonical_3_5_957']);self.assertFalse(r['pilot_absent']);self.assertNotIn('private value',str(r))
 def test_present_conservative(self):
  @contextmanager
  def scope():yield NS()
  def simulated(a,b,out,mark):out['pilot_present_needs_reconcile']=True;raise PermissionError('private')
  with patch.object(g,'parent_scope',scope),patch.object(g,'custody',simulated),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))),patch.dict(g.os.environ,g.EXPECTED,clear=True):
   r=g.run()
  self.assertEqual(r['status'],'PRESENT_NEEDS_RECONCILE');self.assertTrue(r['pilot_present_needs_reconcile']);self.assertFalse(r['pilot_absent']);self.assertEqual(r['writes'],0);self.assertEqual(r['provider_calls'],0);self.assertFalse(r['credential_accessed'])
 def test_read_handle_excludes_write_delete(self):
  calls=[]
  before={'attributes':128,'volume':1,'file_id':'1'*32,'nlink':1,'size':3}
  api=NS(invalid=-1,open=lambda *a:(calls.append(a),123)[1],metadata=lambda h:dict(before),read_acl=lambda h:{},close=lambda h:(calls.append(('close',h)),True)[1])
  with patch.object(g.old,'ancestor'):
   got=g.bounded_locked_read(api,g.LEGACY,(1,'1'*32),1,'fixture',4,reader=lambda a,h,cap:b'abc')
  self.assertEqual(got,b'abc');self.assertEqual(calls[0][1:],(0x80020000,1,None,3,0x00200080,None));self.assertEqual(calls[-1],('close',123))
 def test_read_refuses_alias_and_changes(self):
  meta={'attributes':128,'volume':1,'file_id':'1'*32,'nlink':1,'size':3}
  for key,v in (('attributes',1024),('volume',2),('file_id','2'*32),('nlink',2),('size',5)):
   bad=dict(meta,**{key:v});calls=[]
   api=NS(invalid=-1,open=lambda *a:123,metadata=lambda h:bad,read_acl=lambda h:{},close=lambda h:(calls.append(h),True)[1])
   with patch.object(g.old,'ancestor'),self.assertRaises((PermissionError,ValueError)):
    g.bounded_locked_read(api,g.LEGACY,(1,'1'*32),1,'fixture',4,reader=lambda *a:(_ for _ in ()).throw(AssertionError('read forbidden')))
   self.assertEqual(calls,[123])
  values=iter((meta,dict(meta,size=4)))
  api=NS(invalid=-1,open=lambda *a:123,metadata=lambda h:next(values),read_acl=lambda h:{},close=lambda h:True)
  with patch.object(g.old,'ancestor'),self.assertRaises(PermissionError):
   g.bounded_locked_read(api,g.LEGACY,(1,'1'*32),1,'fixture',4,reader=lambda *a:b'abc')
 def test_stop_reason_allowlist(self):
  @contextmanager
  def scope():yield NS()
  for exc,wanted in ((g.Stop('EXTRA_LEGACY_EXPOSURE'),'EXTRA_LEGACY_EXPOSURE'),(g.Stop('private raw path'),'CUSTODY_UNVERIFIED'),(RuntimeError('private raw path'),'CUSTODY_UNVERIFIED')):
   def simulated(*a):raise exc
   with patch.object(g,'parent_scope',scope),patch.object(g,'custody',simulated),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))),patch.dict(g.os.environ,g.EXPECTED,clear=True):
    r=g.run()
   self.assertEqual(r['reason'],wanted);self.assertFalse(r['provider_billing_reconciled']);self.assertNotIn('private raw path',str(r))
class DiagnosticTests(unittest.TestCase):
 def run_case(self,scope,worker):
  with patch.object(g,'parent_scope',scope),patch.object(g,'custody',worker),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))),patch.dict(g.os.environ,g.EXPECTED,clear=True):return g.run()
 def test_native_classes_privacy(self):
  err=OSError('private raw path');err.winerror=32
  cases=((g.old.StoreStop('ANCESTOR_LOCAL'),'STORE_ANCESTOR_LOCAL'),(g.fs.FsStop('FS_FILE_ID'),'FS_FILE_ID'),
         (g.fs.acl.AclStop('ACL_GENERIC'),'ACL_GENERIC'),(g.AuthorityStop('BASE_COUNTS'),'BASE_COUNTS'),
         (g.AuthorityStop('private raw path'),'AUTHORITY_REFUSED'),(err,'OS_SHARING_VIOLATION'),
         (g.sqlite3.OperationalError('private raw path'),'SQLITE_OPERATIONAL'))
  @contextmanager
  def scope():yield NS()
  for exc,reason in cases:
   def worker(a,b,out,mark):
    mark('CACHE_RUNNER');out['cache_root_pin']=True;raise exc
   r=self.run_case(scope,worker)
   self.assertEqual((r['failed_stage'],r['native_reason']),('CACHE_RUNNER',reason))
   self.assertIn(reason,g.NATIVE_REASONS);self.assertFalse(r['cache_root_pin']);self.assertFalse(r['stable_custody'])
   self.assertNotIn('private raw path',json.dumps(r))
 def test_parent_entry_exit(self):
  @contextmanager
  def entry():raise g.old.StoreStop('TOKEN');yield
  @contextmanager
  def exit_():yield NS();raise g.old.StoreStop('DIRECTORY_CHANGE')
  def forbidden(*a):raise AssertionError('must not call')
  def success(a,b,out,mark):mark('FINAL_SCOPE');out['stable_custody']=True
  for scope,worker,stage,reason in ((entry,forbidden,'PARENT_SCOPE','STORE_TOKEN'),(exit_,success,'PARENT_SCOPE_EXIT','STORE_DIRECTORY_CHANGE')):
   r=self.run_case(scope,worker)
   self.assertEqual((r['failed_stage'],r['native_reason']),(stage,reason));self.assertFalse(r['stable_custody'])
 def test_actual_stage_stops_before_legacy_read(self):
  import sys
  from pathlib import PureWindowsPath
  opened=[];read=[];events=[]
  class F:
   def fileno(self):return 5
   def seek(self,*a):pass
   def __enter__(self):return self
   def __exit__(self,*a):pass
  class P(PureWindowsPath):
   def open(self,*a):return F()
  @contextmanager
  def hold(p,c):opened.append(str(p));yield p
  @contextmanager
  def handle(p,absent_ok=False):yield None
  def metadata(p):
   directory=p.name not in ("resources.lock","resources.json")
   return {'attributes':16 if directory else 128,'volume':1,'file_id':'1'*32,'nlink':1,'size':10}
  api=NS(hold=hold,handle=handle,metadata=metadata,read_acl=lambda p:p)
  scope=NS(api=api,local=P(r'C:\\Users\\fixture\\AppData\\Local'),volume=1,sid='fixture',check=lambda:None)
  def acl(p,*a,**kw):
   if p==P(g.ROOT):raise g.old.StoreStop('ANCESTOR_LOCAL')
  def read_config(api,p,*a,**kw):
   read.append(p.name)
   return json.dumps({'system':'GENERAL','ledger_path':str(g.LEGACY)}).encode()
  with patch.object(g,'Path',P),patch.object(g.old,'ancestor',acl),patch.object(g,'bounded_locked_read',read_config),patch.object(g.os,'lstat',return_value=NS()),patch.object(g.os,'fstat',return_value=NS()),patch.object(g,'verify_lock'),patch.dict(sys.modules,{'msvcrt':NS(LK_NBLCK=1,LK_UNLCK=2,locking=lambda *a:None)}):
   with self.assertRaises(g.old.StoreStop):g.custody(scope,g.EXPECTED,g.flags(),events.append)
  self.assertEqual(events[-1],'CACHE_RUNNER');self.assertEqual(read,['resources.json'])
  self.assertNotIn(str(g.LEGACY),opened)
if __name__=='__main__':unittest.main(verbosity=2)
