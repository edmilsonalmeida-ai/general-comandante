import ctypes as c
from ctypes import wintypes as w
from contextlib import contextmanager
from hashlib import sha256
import importlib,json,sys,types,unittest
from unittest.mock import patch
from pathlib import PureWindowsPath
# Mock only; original native dependencies are deliberately NOT executed.
core=types.ModuleType('core');old=types.ModuleType('core.p2_windows_store35')
fs=types.ModuleType('core.p2_windows_filesystem35')
fs.metadata=lambda row,**kw:row
fs.acl=types.SimpleNamespace(SYSTEM='mock-system',ADMIN='mock-admin')
old.ancestor=lambda *a,**k:None
pilot=types.ModuleType('pilot8_windows_store');pilot.parent_scope=None
with patch.dict(sys.modules,{'core':core,'core.p2_windows_store35':old,
                             'core.p2_windows_filesystem35':fs,'pilot8_windows_store':pilot}):
    import e26_diag as d
class API:
    c=c;w=w
    def __init__(self):
        self.ctl=0x8404;self.rev=1;self.present=1;self.defaulted=0
        self.second=300;self.valid=True;self.count=0;self.free_count=0;self.drift=False
    def sec(self,h,obj,info,owner,group,dacl,sacl,sd):
        assert obj==1 and info==7 and sacl is None
        for ptr,val in ((owner,100),(group,200),(dacl,300),(sd,400)):
            ptr._obj.value=val
        self.count+=1;return 0
    def control(self,sd,ctl,rev):
        assert sd.value==400
        ctl._obj.value=self.ctl;rev._obj.value=self.rev;return True
    def get(self,sd,present,dacl,defaulted):
        assert sd.value==400
        present._obj.value=self.present;dacl._obj.value=self.second;defaulted._obj.value=self.defaulted
        return True
    def free(self,sd):assert sd.value==400;self.free_count+=1
    def sid(self,ptr):return {100:'mock-user',200:'mock-group'}[ptr.value]
    def parse_aces(self,ptr):
        assert ptr.value==300
        return [{'kind':'allow','sid':'mock-foreign','mask':2 if self.drift and self.count>1 else 1,'flags':0}]
    def metadata(self,h):return (1,2) if h=='ROOT' else (1,1)
    def read_acl(self,h):assert h=='DRIVE';return {'stable':True}
    @contextmanager
    def hold(self,path,code):
        assert code=='PATH'
        assert path in (d.ROOT,PureWindowsPath(d.ROOT.anchor))
        yield 'ROOT' if path==d.ROOT else 'DRIVE'
    def binds(self):return (lambda sd:self.valid,self.get)
class Tests(unittest.TestCase):
    def test_coherent(self):
        a=API();r=d.coherent_acl(a,1,a.binds())
        self.assertEqual(r[:3],(1,0x8404,False));self.assertEqual(a.count,a.free_count)
    def test_refusal(self):
        for key,value in [('rev',2),('second',301),('second',0),('present',0),
                          ('defaulted',1),('ctl',0x8400),('valid',False),('present',2)]:
            with self.subTest(key=key):
                a=API();setattr(a,key,value)
                with self.assertRaises(d.Stop):d.coherent_acl(a,1,a.binds())
                self.assertEqual(a.count,1);self.assertEqual(a.free_count,1)
    def test_native_fence(self):
        a=API();scope=types.SimpleNamespace(api=a,sid='mock-user',volume=1,check=lambda:None)
        pin=sha256(json.dumps((1,2),separators=(',',':')).encode('ascii')).hexdigest()
        with patch.object(d,'Path',PureWindowsPath),patch.object(d,'ROOT_ID',pin):
            result=d.native(scope,a.binds())
            self.assertEqual(result['category'],'UNPROTECTED')
            self.assertTrue(result['root_native_verified'])
            self.assertFalse(result['repair_authorized'])
            self.assertEqual(a.count,3)
            self.assertNotIn('mock-',json.dumps(result))
            a=API();scope.api=a;a.drift=True
            with self.assertRaises(d.Stop):d.native(scope,a.binds())
        a=API();scope.api=a
        with patch.object(d,'Path',PureWindowsPath):
            with self.assertRaises(d.Stop):d.native(scope,a.binds())
        self.assertEqual(a.count,0) # no ACL read on prior identity mismatch
    def test_run_fail_closed(self):
        self.assertEqual(d.run(),d.unproven())
if __name__=='__main__':unittest.main()
