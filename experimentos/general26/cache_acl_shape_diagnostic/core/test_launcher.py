"""Static workflow policy and actual isolated launcher result validator tests."""
import ast,json,pathlib,types,unittest
from classify26 import classify
HERE=pathlib.Path(__file__).resolve().parent
WF=HERE/"general26-cache-acl-shape-readonly-lab.yml"
data=WF.read_text("utf-8")
source="\n".join(line[10:] for line in data.split("          \"\"\"Official",1)[1].splitlines()[1:])
source='"""Official protected workflow."""\n'+source
namespace={'__name__':'offline_test_only'}
exec(compile(source,str(WF),'exec'),namespace)
ROOT_ID="e5642a1476e7953e69f7fa54b66f9c02fe76941fa6f0fcaf264e3f0279b78cce"
def unproven():
    return dict(status="DACL_OBSERVATION_UNPROVEN",root_native_verified=False,
                runner_token_verified=False,root_fileid_digest=None,writes=0,
                provider_calls=0,credential_accessed=False,ledger_read=False,
                scheduled_task_verified=False,repair_authorized=False)
probe=types.SimpleNamespace(unproven=unproven,ROOT_ID=ROOT_ID)
def row(ctl=0x9404):
    return dict(unproven(),**classify(1,ctl,True,True,bool(ctl&8),True,
        [{'kind':'allow','flags':0}]),root_native_verified=True,
        runner_token_verified=True,root_fileid_digest=ROOT_ID)
class Tests(unittest.TestCase):
    def test_policy(self):
        self.assertIn("on:\n  workflow_dispatch:\npermissions: {}",data)
        self.assertIn("cancel-in-progress: false",data)
        for marker in ["refs/heads/main","github.run_attempt == '1'","environment: lab",
                      "[self-hosted, Windows, X64, general-lab]","python.exe -I -B -S {0}",
                      "GITHUB_WORKFLOW_SHA","ssl.CERT_REQUIRED","ProxyHandler({})"]:
            self.assertIn(marker,data)
        for absent in ("pull_request:","schedule:","push:","secrets.","actions/checkout"):
            self.assertNotIn(absent,data)
        self.assertEqual(len(namespace['PINS']),6)
    def test_result(self):
        fn=namespace['validate_observation']
        self.assertFalse(fn(unproven(),probe))
        for ctl in (0x8404,0x9404,0x9005,0x9504):self.assertTrue(fn(row(ctl),probe))
        for field,value in [('root_fileid_digest','wrong'),('repair_authorized',True),
                            ('owner_sid','PRIVATE'),('entry_count',True),
                            ('unknown_flags_count',1),('control_fixture_match',False),
                            ('category','FAKE'),('writes',1),('self_relative',False)]:
            with self.subTest(field=field):
                r=row();r[field]=value
                with self.assertRaises(namespace['Halt']):fn(r,probe)
        s=unproven();s['root_native_verified']=True
        with self.assertRaises(namespace['Halt']):fn(s,probe)
    def test_fixture_static(self):
        f=(HERE/"native_fixture.py").read_text("utf-8")
        ast.parse(f)
        self.assertIn('"RUNNER_ENVIRONMENT":"github-hosted"',f)
        self.assertIn("tempfile.mkdtemp",f)
        self.assertNotIn("diag.run(",f)
        self.assertNotIn("diag.ROOT",f)
        for absent in ("SetSecurity","chmod","rmdir","unlink","subprocess","requests","urllib"):
            self.assertNotIn(absent,f)
if __name__=='__main__':unittest.main()
