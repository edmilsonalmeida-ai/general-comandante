"""Pure launcher/packaging contracts; never contact Windows/WSL, GitHub or PG."""
from contextlib import contextmanager
import hashlib,json,textwrap,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from scripts import general35_d3_carry_anchor_lab as l
from core import p2_d3_carry_anchor35 as a

ROOT=Path(__file__).resolve().parents[1]
WORKFLOW=ROOT/'experimentos/general35/general35-p2-d3-carry-anchor-lab.yml.example'
PINS=ROOT/'experimentos/general35/d3-carry-anchor-source-pins.json'
def fixture_summary():
    return a.ReadonlyAnchor(None,lambda:True,lambda:True,'a'*64,'b'*64).receipt()

class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.events=[];self.pins={'fixture':'private-not-output'}
        self.channels=SimpleNamespace(d2_inventory=lambda:self.pins)
        self.lease=True
        def execute(sql):
            if sql==l.SESSION_IDENTITY:return SimpleNamespace(fetchone=lambda:(99,True))
            if sql=='SELECT pg_advisory_unlock(350026,350035)':
                self.events.append('release');self.lease=False
                return SimpleNamespace(fetchone=lambda:(True,))
            if sql==l.LOCK_QUERY:return SimpleNamespace(fetchone=lambda:(self.lease,))
            raise AssertionError('unexpected SQL')
        self.conn=SimpleNamespace(execute=execute)
        self.broker=object();self.ring=object()
    def scope(self,*,fail_exit=False,unsafe=False):
        @contextmanager
        def open_scope(c,b,*,lease):
            self.assertIs(c,self.conn);self.assertIs(b,self.broker)
            self.assertTrue(lease());self.events.append('anchor-enter')
            summary=fixture_summary()
            if unsafe:summary['dispatch_authorized']=True
            yield SimpleNamespace(verify_files=lambda:True,receipt=lambda:summary)
            self.events.append('anchor-exit')
            if fail_exit:raise PermissionError('private failure')
        return open_scope
    def run_fixture(self,**kw):
        def bind(pins,connect):
            self.assertEqual(pins,self.pins)
            with self.assertRaises(PermissionError):connect()
            self.events.append('bind');return self.broker,self.ring
        with patch.object(l,'exclusive',side_effect=lambda c:self.events.append('exclusive')), \
             patch.object(l,'lease_callback',return_value=lambda:self.lease), \
             patch.object(l,'binding',side_effect=bind),patch.object(l.anchor,'completed_scope',side_effect=self.scope(**kw)):
            return l.run(self.conn,self.channels,self.pins)
    def test_release_only_after_clean_anchor_exit(self):
        out=self.run_fixture()
        self.assertEqual(self.events,['exclusive','bind','anchor-enter','anchor-exit','release'])
        self.assertFalse(out['dispatch_authorized']);self.assertTrue(out['lease_released'])
        self.assertFalse(out['native_owner_approval_proven']);self.assertFalse(out['native_actor_sessions_proven'])
        self.assertNotIn(self.pins['fixture'],str(out))
    def test_exit_failure_never_success_or_release(self):
        with self.assertRaises(PermissionError):self.run_fixture(fail_exit=True)
        self.assertNotIn('release',self.events)
    def test_invalid_output_never_success_or_release(self):
        with self.assertRaises(PermissionError):self.run_fixture(unsafe=True)
        self.assertNotIn('release',self.events)
    def test_release_guard_failure_refused(self):
        original=self.conn.execute
        self.conn.execute=lambda sql:SimpleNamespace(fetchone=lambda:(False,)) if sql.startswith('SELECT pg_advisory_unlock') else original(sql)
        with self.assertRaises(PermissionError):self.run_fixture()
    def test_exact_inline_package_and_parser_contract(self):
        source=WORKFLOW.read_text().split('        run: |\n',1)[1]
        scope={'__name__':'fixture'};exec(compile(textwrap.dedent(source),'<inactive fixture>','exec'),scope)
        pins=json.loads(PINS.read_text());self.assertEqual(scope['FILES'],pins['source_order'])
        self.assertEqual(scope['SOURCE_MAP'],pins['source_path_overrides'])
        self.assertEqual(len(scope['FILES']),78);self.assertEqual(len(set(scope['FILES'])),78)
        self.assertEqual(hashlib.sha256(b''.join(bytes.fromhex(pins['sha256'][f]) for f in scope['FILES'])).hexdigest(),scope['PIN'])
        self.assertEqual(scope['PIN'],pins['aggregate_sha256'])
        for f in ('core/p2_d3_carry_anchor35.py','scripts/general35_d3_carry_anchor_lab.py'):
            self.assertEqual(hashlib.sha256((ROOT/f).read_bytes()).hexdigest(),pins['sha256'][f])
        valid={**fixture_summary(),'signer_inventory_rechecked':9,'lease_released':True,'paid_usd':0,'operational_go':False}
        def process(out,rc=0,err=b''):
            return SimpleNamespace(returncode=rc,stdout=out,stderr=err)
        self.assertEqual(scope['parse'](process(json.dumps(valid).encode())),(valid,None))
        for k,v in (('receipts',266),('historical',76),('lease_released',False),('dispatch_authorized',True),('native_owner_approval_proven',True),('prospective_carry_file_sha256','private')):
            bad=dict(valid,**{k:v})
            with self.assertRaises(PermissionError):scope['parse'](process(json.dumps(bad).encode()))
        with self.assertRaises(PermissionError):scope['parse'](process(b'{"status":"duplicate","status":"x"}'))
        with self.assertRaises(PermissionError):scope['parse'](process(json.dumps(valid).encode(),err=b'private trace'))
        self.assertEqual(scope['parse'](process(b'private traceback',1)),(None,'CHILD_STOP'))
        self.assertEqual(scope['parse'](process(b'D3_CARRY_ANCHOR_STOP LEASE_RELEASE RECONCILE_READ_ONLY\n',1)),(None,'LEASE_RELEASE'))
if __name__=='__main__':unittest.main()
