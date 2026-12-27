import unittest,json
from unittest.mock import patch
from contextlib import contextmanager
from types import SimpleNamespace as NS
from pathlib import PureWindowsPath
import e26_acl_eligibility as g
S='S-1-5-21-1-2-3-1000';U='S-1-5-32-545'
def row(*,owner=S,mask=0x12019f,flags=0):
    return {'owner':owner,'dacl_present':True,'protected':True,'aces':[{'kind':'allow','sid':S,'mask':0x1f01ff,'flags':0},{'kind':'allow','sid':U,'mask':mask,'flags':flags}]}
class Test(unittest.TestCase):
    def assess(self,r,c=0x9404):
        out=g.flags();reason=g.assess(r,c,S,out);self.assertFalse(out['repair_authorized']);self.assertFalse(out['ledger_read']);self.assertNotIn(S,json.dumps(out));self.assertNotIn(U,json.dumps(out));return reason,out
    def test_eligible_controls(self):
        for c in (0x9004,0x9404):
            why,r=self.assess(row(),c);self.assertEqual(why,'NONE');self.assertTrue(r['proposed_subset']);self.assertTrue(r['eligible_for_owner_review']);self.assertFalse(r['scheduled_task_verified'])
    def test_owner_and_control(self):
        self.assertEqual(self.assess(row(owner=U))[0],'OWNER_UNTRUSTED')
        for c in (0x8404,0x9504,0x9000,True):self.assertEqual(self.assess(row(),c)[0],'DACL_UNSUPPORTED')
    def test_flags_and_type(self):
        for f in (1,2,4,8,16):self.assertEqual(self.assess(row(flags=f))[0],'ACE_FLAGS_PRESENT')
        r=row();r['aces'][1]['kind']='opaque';self.assertEqual(self.assess(r)[0],'ACE_TYPE_UNSUPPORTED')
    def test_count_and_subset(self):
        self.assertEqual(self.assess(row(mask=1))[0],'NO_OFFENDER')
        why,r=self.assess(row(mask=2));self.assertEqual(why,'NONE');self.assertTrue(r['proposed_subset'])
        r=row();r['aces'].append({'kind':'allow','sid':'S-1-1-0','mask':2,'flags':0});self.assertEqual(self.assess(r)[0],'MULTIPLE_OFFENDERS')
    def test_native_roots_only_and_recheck(self):
        opened=[]
        @contextmanager
        def hold(p,code):opened.append(p);yield p
        def metadata(p):return {'attributes':16,'volume':1,'file_id':('1' if p==PureWindowsPath('C:/') else '2')*32,'nlink':1,'size':0}
        acl=lambda p:row(mask=1) if p==PureWindowsPath('C:/') else row()
        scope=NS(api=NS(hold=hold,metadata=metadata,read_acl=acl),volume=1,sid=S,check=lambda:None)
        with patch.object(g,'Path',PureWindowsPath),patch.object(g,'control',return_value=0x9404):
            out=g.flags();self.assertEqual(g.native(scope,out),'NONE')
            self.assertEqual(set(opened),{PureWindowsPath('C:/'),PureWindowsPath(g.ROOT)});self.assertTrue(out['root_native_verified']);self.assertEqual(len(out['root_fileid_digest']),64)
        opened.clear();calls=[0]
        def drift(p):
            if p!=PureWindowsPath('C:/'):
                calls[0]+=1;return row(mask=2 if calls[0]>1 else 0x12019f)
            return row(mask=1)
        scope.api.read_acl=drift
        with patch.object(g,'Path',PureWindowsPath),patch.object(g,'control',return_value=0x9404),self.assertRaises(g.Stop):g.native(scope,g.flags())
    def test_parent_exit_clears(self):
        @contextmanager
        def parent():yield NS();raise PermissionError('private raw ACL')
        def native(a,out):out.update(root_native_verified=True,root_fileid_digest='a'*64,eligible_for_owner_review=True);return 'NONE'
        with patch.object(g,'parent_scope',parent),patch.object(g,'native',native),patch.object(g,'cache_pin',return_value=True),patch.object(g,'sys',NS(platform='win32',flags=NS(isolated=True,dont_write_bytecode=True,no_site=True))):r=g.run()
        self.assertEqual(r['reason'],'NATIVE_REFUSED');self.assertFalse(r['root_native_verified']);self.assertIsNone(r['root_fileid_digest']);self.assertNotIn('private raw ACL',json.dumps(r))
if __name__=='__main__':unittest.main(verbosity=2)
