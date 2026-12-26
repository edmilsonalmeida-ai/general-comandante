"""Offline P2 actor channel tests. No installed identities or external broker."""
import copy,json,unittest,subprocess,sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from hashlib import sha256
from uuid import uuid4
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import p2_channel_actor35 as a
from core.p2_assessment35 import lesson,make_challenge,canonical as lesson_canonical

class Channel(unittest.TestCase):
    def setUp(self):
        self.role='general'
        self.config={'seal':'a'*64,'nonce':'b'*32,
                     'actors':{r:'actor-'+r for r in a.ROLES},
                     'sessions':{r:str(uuid4()) for r in a.ROLES}}
        self.key=Ed25519PrivateKey.generate()
        self.requests=[]
        self.frames=[]
        self.tamper=None
        self.raw=lesson_canonical(lesson())

    def run_channel(self,role='general',mutation=None):
        self.role=role
        actor=self.config['actors'][role];sid=self.config['sessions'][role]
        ring,s=a.scope(self.config,role,actor,sid)
        self.frames=[{'mode':'P2_CYCLE1','cycle':s.cycle_id,'role':role,'actor':actor,'session':sid}]
        source={'source_hex':self.raw.hex()}
        def read(limit):
            if self.frames:
                v=self.frames.pop(0);return a.canonical(v)+b'\n'
            raise TimeoutError('stop; no retry')
        def write(raw):
            packet=json.loads(raw)
            if 'state' in packet:
                self.assertEqual(packet,{'state':'P2_CYCLE1_ACTOR_OK'});return
            self.assertEqual(set(packet),{'request','answer_hex'} if 'answer_hex' in packet else {'request'})
            signed=packet['request'];f=signed['frame'];self.requests.append(f)
            self.key.public_key().verify(bytes.fromhex(signed['signature']),a.canonical(f))
            op=f['action'];args=f['args'];data=sid
            if op in ('ack','send'):data=args['message_id']
            elif op=='put_memory':data={'key':args['key'],'version':args['version']}
            elif op=='read_messages':
                data=[{'message_id':a.message_id(s.cycle_id,role),'sender':ring.member('micelio'),
                       'recipient':actor,'reply_to':None,'payload':{'ref':a.REF},'acknowledged':False}]
            stamp=datetime.now(timezone.utc)
            result_text=a.canonical(data).decode()
            result={'receipt':{'receipt_id':str(uuid4()),'generation':2,'agent_id':actor,'session_id':sid,
                        'action':op,'subject':args.get('message_id',args.get('key',sid)),
                        'request_sha256':a.digest(f),'result_sha256':sha256(result_text.encode()).hexdigest(),
                        'repeated':False,'recorded_at':stamp.isoformat()},'data':data,'result_text':result_text}
            next_frames=[result]
            if (role=='micelio' and op=='open') or op=='read_messages':next_frames.append(copy.deepcopy(source))
            send_count=sum(q['action']=='send' for q in self.requests)
            stage=None
            if (role=='micelio' and op=='send' and send_count==8) or (role!='micelio' and op=='put_memory' and args['key'].startswith('p2.lesson.')):
                stage='comprehension'
            elif 'answer_hex' in packet and sum(q['action']=='put_memory' for q in self.requests)==2:stage='practice'
            if stage:
                nonce=a.digest(['p2-assessment',s.cycle_id,role,actor,sid,stage])[:32]
                next_frames.append({'challenge':make_challenge(role,stage,nonce,stamp)})
            if mutation:mutation(op,next_frames)
            self.frames.extend(next_frames)
        a.serve(self.config,role,actor,sid,self.key,read,write)
        self.assertFalse(self.frames)

    def test_all_roles(self):
        for role in a.ROLES:
            with self.subTest(role=role):
                self.requests=[]
                self.run_channel(role)
                self.assertEqual(len(self.requests),13 if role=='micelio' else 7)

    def test_wrong_role_and_session(self):
        cfg=copy.deepcopy(self.config)
        with self.assertRaises(PermissionError):a.scope(cfg,'general',cfg['actors']['micelio'],cfg['sessions']['general'])
        with self.assertRaises(PermissionError):a.scope(cfg,'general',cfg['actors']['general'],cfg['sessions']['micelio'])

    def test_invalid_scope(self):
        cfg=copy.deepcopy(self.config);cfg['sessions']['micelio']=cfg['sessions']['general']
        with self.assertRaises(PermissionError):a.scope(cfg,'general',cfg['actors']['general'],cfg['sessions']['general'])

    def test_wrong_request_hash(self):
        def mutate(op,frames):frames[0]['receipt']['request_sha256']='c'*64
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)
        self.assertEqual(len(self.requests),1)

    def test_wrong_memory(self):
        def mutate(op,frames):
            if op=='put_memory':frames[0]['data']['key']='unexpected'
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)

    def test_source_pin(self):
        self.raw+=b'x'
        with self.assertRaises(PermissionError):self.run_channel()
        self.assertEqual([r['action'] for r in self.requests],['open','read_messages'])

    def test_wrong_delivery(self):
        def mutate(op,frames):
            if op=='read_messages':
                d=frames[0]['data'];d[0]['payload']['ref']='sha256:'+'0'*64
                frames[0]['result_text']=a.canonical(d).decode()
                frames[0]['receipt']['result_sha256']=sha256(frames[0]['result_text'].encode()).hexdigest()
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)
        self.assertEqual(len(self.requests),2)

    def test_challenge_scope_and_stage(self):
        def mutate(op,frames):
            if len(frames)>1 and 'challenge' in frames[1]:frames[1]['challenge']['stage']='retention'
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)

    def test_challenge_nonce(self):
        def mutate(op,frames):
            if len(frames)>1 and 'challenge' in frames[1]:frames[1]['challenge']['nonce']='f'*32
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)

    def test_timeout_no_retry(self):
        def mutate(op,frames):frames.clear()
        with self.assertRaises(TimeoutError):self.run_channel(mutation=mutate)
        self.assertEqual(len(self.requests),1)

    def test_cli_refuses_wrong_mode(self):
        path=Path(__file__).resolve().parents[1]/'scripts/general35_p2_actor_cli.py'
        p=subprocess.run([sys.executable,'-I','-B',str(path),'arbitrary','general','/',
                          str(uuid4()),'a'*64],input=b'',capture_output=True,timeout=5)
        self.assertNotEqual(p.returncode,0)
        self.assertEqual(p.stdout,b'')
        self.assertEqual(p.stderr,b'P2_ACTOR_STOP\n')

    def test_wrong_receipt_session(self):
        def mutate(op,frames):frames[0]['receipt']['session_id']=str(uuid4())
        with self.assertRaises(PermissionError):self.run_channel(mutation=mutate)
        self.assertEqual(len(self.requests),1)

if __name__=='__main__':unittest.main()
