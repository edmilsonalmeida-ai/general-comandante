import sys,types,unittest,hashlib
from unittest.mock import patch
from pathlib import PureWindowsPath
from contextlib import contextmanager
from core import p2_windows_store35 as nt
from core import p2_retention_storage35 as m
class Api:
 def __init__(self):self.names={};self.calls=[]
 def create_directory(self,p,s):
  self.calls.append(('directory',p.name))
  if p in self.names:raise PermissionError()
  self.names[p]=set()
 @contextmanager
 def hold(self,p,code):yield p
 def absent(self,p,code):
  if p.name in self.names.get(p.parent,set()):raise PermissionError()
 def create_database(self,p,s,volume):
  self.calls.append(('database',p.name));self.names[p.parent].add(p.name);return (1,'file-d2')
class Store:
 def __init__(self,api,sid,directory,refs,token,integrity):
  self.api,self.sid,self.directory,self.refs,self.token,self.integrity=api,sid,directory,refs,token,integrity
  self.active=True;self.volume=1
 def check(self):pass
 def retained_names(self):return {nt.ADMISSION}
 def verify(self,name,expected=None):return ('d1',('ancestor',))
 def file(self,path,kind):return (1,'file-d2' if kind=='database' else 'rollback')
class Tests(unittest.TestCase):
 def setUp(self):
  self.api=Api();self.local=PureWindowsPath('C:/Users/user/AppData/Local')
  refs=[(self.local,((1,'local'),{}),{}),(self.local/nt.AREA,((1,'base'),{}),{})]
  self.base=Store(self.api,'S-1-fixture',self.local/nt.AREA,refs,{},('integrity',1))
  self.base.runtime=('fixture',);self.base.retained=('id',m.B_ANCHOR,m.C_ADMISSION);self.lease=True
  for obj,key,value in [(m.sys,'platform','win32'),(m.sys,'flags',types.SimpleNamespace(isolated=True,dont_write_bytecode=True)),(nt,'Store',Store)]:
   pp=patch.object(obj,key,value);pp.start();self.addCleanup(pp.stop)
  for obj,key,kwargs in [(nt,'_directory',dict(return_value=((1,'sibling'),{}))),(nt.acl,'_effective_directory_access',dict(return_value=True)),(m.os,'listdir',dict(side_effect=lambda p:list(self.api.names[p])))]:
   pp=patch.object(obj,key,**kwargs);pp.start();self.addCleanup(pp.stop)
 def storage(self):return m.Storage(self.base,lambda:self.lease)
 def test_fixed_sibling_and_new_file(self):
  s=self.storage();self.assertEqual(self.api.calls,[])
  ident=s.allocate();self.assertEqual(s.directory,self.local/m.AREA);self.assertEqual(self.api.calls,[('directory',m.AREA),('database',m.FILENAME)])
  self.assertEqual(s.verify(ident),ident)
  with self.assertRaises(PermissionError):s.allocate()
  self.api.names[s.directory].add(m.FILENAME+'-journal')
  self.assertEqual(s.verify(ident,rollback=True),ident)
  with self.assertRaises(PermissionError):s.verify(ident)
  s.close()
 def test_wrong_pin_or_lease_before_effect(self):
  self.base.retained=('id',m.B_ANCHOR,'0'*64)
  with self.assertRaises(PermissionError):self.storage()
  self.base.retained=('id',m.B_ANCHOR,m.C_ADMISSION);s=self.storage();self.lease=False
  with self.assertRaises(PermissionError):s.allocate()
  self.assertEqual(self.api.calls,[])
 def test_existing_directory_never_recreated(self):
  s=self.storage();self.api.names[s.directory]={'retained'}
  with self.assertRaises(PermissionError):s.allocate()
  with self.assertRaises(PermissionError):s.allocate()
  self.assertEqual(self.api.names[s.directory],{'retained'})
  self.assertEqual(self.api.calls,[('directory',m.AREA)])
if __name__=='__main__':
 unittest.main(verbosity=2)
