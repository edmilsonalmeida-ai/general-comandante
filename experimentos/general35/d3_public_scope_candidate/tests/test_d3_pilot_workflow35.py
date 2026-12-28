"""Offline workflow/source boundary validation; no real network, DB or host."""
import ast,base64,hashlib,json,re,unittest
from pathlib import Path
from core import d3_pilot_approval35 as a,d3_pilot_https35 as h,d3_pilot_public_get35 as p
class PilotWorkflow(unittest.TestCase):
    def test_historical_approvals_never_reused(self):
        for r,w in ((52382001781,99),(52368342996,99),(52085302400,99),(99,471786489),(99,470103884)):
            with self.assertRaises(Exception):a.ExpectedJob(r,w,'a'*40,'b'*64,a.scope_pin()).body()
    def test_exact_new_workflow_and_bundle(self):
        cand=Path(__file__).resolve().parents[1];root=cand.parents[2]
        wf=(cand/'general35-g4-forrageiras-pilot-lab.yml.example').read_text()
        self.assertIn('environment: lab',wf);self.assertIn('workflow_dispatch:',wf)
        self.assertNotIn('pull_request:',wf);self.assertNotIn('schedule:',wf)
        self.assertIn('github.run_attempt == \'1\'',wf);self.assertIn('permissions: {}',wf)
        self.assertEqual(wf.count('# G4_PILOT_SCOPE_SHA256='+a.scope_pin()),1)
        fs=ast.literal_eval(re.search(r'^          FILES=(.*)$',wf,re.M)[1])
        mp=ast.literal_eval(re.search(r'^          SOURCE_MAP=(.*)$',wf,re.M)[1])
        pin=re.search(r"^          PIN='([a-f0-9]{64})'$",wf,re.M)[1]
        self.assertEqual(len(fs),len(set(fs)));self.assertEqual(len(fs),101)
        self.assertEqual(hashlib.sha256(b''.join(hashlib.sha256((root/mp.get(f,f)).read_bytes()).digest() for f in fs)).hexdigest(),pin)
        compile('\n'.join(l[10:] for l in wf.split('        run: |\n',1)[1].splitlines()),'workflow','exec')
        compile(h.WORKER,'approval-worker','exec');compile(p.WORKER,'public-worker','exec')
    def test_exact_public_response_parser(self):
        body={'url':p.URL,'status':200,'content_type':'application/json','encoding':'identity','raw_base64':base64.b64encode(b'{}').decode()}
        self.assertEqual(p.parse(p.canonical(body)+b'\n').body,b'{}')
        for bad in [dict(body,url='https://evil.test'),dict(body,status=True),dict(body,encoding='gzip'),dict(body,raw_base64='!!!!')]:
            with self.assertRaises(Exception):p.parse(p.canonical(bad)+b'\n')
if __name__=='__main__':unittest.main(verbosity=2)
