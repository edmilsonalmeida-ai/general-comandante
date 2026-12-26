"""Offline fixtures only; no ACL API, directory, storage, Windows or WSL."""
import copy
import unittest
from pathlib import PureWindowsPath
from unittest.mock import patch
from core import p2_windows_acl35 as p

USER='S-1-5-21-111-222-333-1001'
OTHER='S-1-5-32-545'
def ace(sid=USER,mask=0x1f01ff,flags=3,kind='allow'):
    return dict(sid=sid,mask=mask,flags=flags,kind=kind)
def sample():
    local=PureWindowsPath(r'C:\Users\User\AppData\Local')
    leaf=local/'GENERAL'
    dirs=[]
    for path in list(reversed(leaf.parents))+[leaf]:
        dirs.append(dict(path=str(path),attributes=16,owner=USER,dacl_present=True,
                         aces=[ace(),ace(p.ADMIN),ace(p.SYSTEM)]))
    dirs[0]['aces'].append(ace(OTHER,0xa0120089,0)) # replace in test with allowed read mask
    dirs[0]['aces'][-1]['mask']=0xa01200a9
    return dict(identity=USER,native_local=str(local),env_local=str(local),
                volume={'root':'C:\\','type':'Fixed','format':'NTFS','device':r'\Device\HarddiskVolume4'},
                dirs=dirs,present_targets=[])
class AclTests(unittest.TestCase):
    def ok(self,d):
        self.assertEqual(p.verify_observation(d)['status'],'P2_WINDOWS_ACL_PREFLIGHT_MATCH_NOT_CREATION')
    def bad(self,d):
        with self.assertRaises(PermissionError):p.verify_observation(d)
    def test_expected_snapshot(self):self.ok(sample())
    def test_readonly_ancestor_not_leaf(self):
        d=sample();d['dirs'][1]['aces'].append(ace(OTHER,0x120089,0));self.ok(d)
        d['dirs'][-1]['aces'].append(ace(OTHER,1));self.bad(d)
    def test_ancestor_mutable_and_unknown_allow(self):
        for mask in (2,4,0x40,0x10000,0x40000,0x80000,0x10000000,0x40000000,0x02000000):
            d=sample();d['dirs'][1]['aces'].append(ace(OTHER,mask,0))
            with self.subTest(mask=mask):self.bad(d)
    def test_inherit_only_future_file(self):
        d=sample();d['dirs'][1]['aces'].append(ace(OTHER,0x10000000,8));self.ok(d)
        d['dirs'][-1]['aces'].append(ace(OTHER,1,9));self.bad(d)
    def test_unsafe_volume_path_identity(self):
        for k,v in (('type','Network'),('format','FAT32'),('device',r'\??\C:\target')):
            d=sample();d['volume'][k]=v;self.bad(d)
        for v in (r'C:Users\User',r'\\server\share\User',r'C:\Users\..\Foo',r'C:\Users\Foo.',r'C:/Users/User',r'C:\Users\Foo:bar',r'C:\Users\\Foo'):
            d=sample();d['native_local']=d['env_local']=v;self.bad(d)
        for v in (p.SYSTEM,p.ADMIN,'S-1-5-18','S-1-5-32-545','malformed'):
            d=sample();d['identity']=v;self.bad(d)
    def test_unknown_owner_dacl_ace(self):
        for mutation in ('owner','dacl','kind','flags','mask','empty'):
            d=sample();a=d['dirs'][-1]
            if mutation=='owner':a['owner']=OTHER
            if mutation=='dacl':a['dacl_present']=False
            if mutation=='kind':a['aces'][0]['kind']='object_allow'
            if mutation=='flags':a['aces'][0]['flags']=64
            if mutation=='mask':a['aces'][0]['mask']=True
            if mutation=='empty':a['aces']=[]
            self.bad(d)
    def test_each_component_and_target(self):
        for i in range(len(sample()['dirs'])):
            d=sample();d['dirs'][i]['attributes']|=p.REPARSE;self.bad(d)
        for n in p.TARGETS:
            d=sample();d['present_targets']=[n];self.bad(d)
        d=sample();d['dirs'][2]['path']=r'C:\Other';self.bad(d)
        d=sample();d['dirs'].pop();self.bad(d)
        d=sample();d['env_local']=r'C:\Users\Other\AppData\Local';self.bad(d)
    def test_deny_no_inference_of_safe_allow(self):
        d=sample();d['dirs'][-1]['aces'].append(ace(OTHER,0x1f01ff,3,'deny'));self.bad(d)
        d=sample();d['dirs'][-1]['aces'].append(ace(OTHER,1));self.bad(d)
    def test_four_independent_counterexamples(self):
        for aces in ([ace(p.ADMIN,1,3)], [ace(USER,1,3)], [ace(USER,0x1f01ff,0)],
                     [ace(USER),ace(USER,0x1f01ff,3,'deny')]):
            d=sample();d['dirs'][-1]['aces']=aces
            with self.subTest(aces=aces):self.bad(d)
    def test_directory_and_inheritable_file_requirements(self):
        d=sample()
        d['dirs'][-1]['aces']=[ace(USER,p.DIR_REQUIRED,0),ace(USER,p.FILE_REQUIRED,9)]
        self.ok(d)
        d['dirs'][-1]['aces'][1]['mask']&=~0x10000
        self.bad(d)
        d=sample();d['dirs'][-1]['aces']=[ace(USER,0x10000000,3)]
        self.ok(d)
    def test_fixture_only_cannot_claim_effective_or_creation(self):
        result=p.verify_observation(sample())
        self.assertFalse(result['effective_directory_access_verified'])
        self.assertFalse(result['creation_proven'])
        self.assertFalse(result['future_file_acl_verified'])
    def test_native_refuses_non_windows_before_launch(self):
        with patch.object(p.sys,'platform','linux'):
            with self.assertRaises(PermissionError):p.native_preflight()
if __name__=='__main__': unittest.main()
