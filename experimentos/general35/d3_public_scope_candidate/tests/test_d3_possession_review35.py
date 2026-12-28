import unittest
from uuid import UUID
from types import SimpleNamespace
from unittest.mock import patch,Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from core import d3_possession_review35 as p,d3_public_scope35 as scope
NOW=1000
class Test(unittest.TestCase):
    def fixture(self,role,n=1):
        k=Ed25519PrivateKey.generate();op,mun=p.ASSIGNMENTS[role]
        f=dict(domain=p.DOMAIN,role=role,actor=f'new35-{n:032x}',public=k.public_key().public_bytes_raw().hex(),session=str(UUID(int=n+100)),nonce=f'{n:032x}',operation=op,municipality=mun,run_id='1234',attempt=1,code_sha256='1'*64,plan_id='2'*64,seal='3'*64,manifest_sha256='4'*64,issued=NOW-1,expires=NOW+30,uid=n+1000,gid=n+1000,pid=n+2000,challenge_nonce=f'{n+200:032x}')
        return f,k
    def item(self,f,k):
        pin=p.sha(f);proof=dict(frame_sha256=pin,signature=k.sign(p.pack(f)).hex())
        return dict(frame=f,proof=proof,role=f['role'],pin=pin,public=k.public_key().public_bytes_raw(),expected_scope={x:f[x] for x in p.SCOPE_FIELDS},ready={x:f[x] for x in ('role','actor','public','uid','gid','pid')})
    def test_seven_distinct(self):
        self.assertEqual(dict(p.ASSIGNMENTS),dict(scope.ASSIGNMENTS))
        items=tuple(self.item(*self.fixture(role,i)) for i,role in enumerate(p.ASSIGNMENTS,1))
        result=p.verify_batch(items,now=NOW)
        self.assertEqual(result['verified'],7);self.assertFalse(result['session_opened']);self.assertFalse(result['dispatch_authorized'])
        self.assertEqual(result['writes'],0);self.assertEqual(result['provider_calls'],0)
    def test_negatives(self):
        f,k=self.fixture('forrageiras');good=self.item(f,k)
        for field,value in [('attempt',True),('attempt',2),('municipality',True),('municipality',5103601),('operation','arbitrary'),('domain','broker35'),('expires',NOW),('nonce','0'*32),('session','not-uuid'),('actor',str(UUID(int=3))),('uid',True),('pid',0),('challenge_nonce','0'*32),('code_sha256','')]:
            bad=dict(f,**{field:value});args=self.item(bad,k)
            with self.subTest(field=field),self.assertRaises(PermissionError):p.verify(**args,now=NOW)
        for changes in [dict(role='engenharia'),dict(public=Ed25519PrivateKey.generate().public_key().public_bytes_raw()),dict(pin='9'*64),dict(expected_scope=dict(good['expected_scope'],plan_id='9'*64)),dict(ready=dict(good['ready'],pid=999))]:
            args=dict(good,**changes)
            with self.assertRaises(PermissionError):p.verify(**args,now=NOW)
        with self.assertRaises(PermissionError):p.verify(**good,now=NOW+31)
        bad=dict(f,extra='command')
        with self.assertRaises(PermissionError):p.verify(**self.item(bad,k),now=NOW)
    def test_ready_and_scoped_actor(self):
        f,k=self.fixture('forrageiras');good=self.item(f,k)
        signer=Mock(wraps=k)
        cli=SimpleNamespace(validate_user=Mock(return_value=(f['uid'],f['gid'])),read_frame=Mock(return_value={'frame':f,'frame_sha256':p.sha(f)}),local_signer=Mock(return_value=(f['actor'],signer)),emit=Mock())
        with patch.object(p.time,'time',return_value=NOW),patch.object(p.os,'getpid',return_value=f['pid']):
            p.prove('forrageiras',good['expected_scope'],actor_cli=cli)
            self.assertEqual(cli.emit.call_args_list[0].args[0],good['ready'])
            p.verify(**dict(good,proof=cli.emit.call_args_list[1].args[0]),now=NOW)
            signer.sign.reset_mock()
            bad=dict(f,plan_id='9'*64);cli.read_frame.return_value={'frame':bad,'frame_sha256':p.sha(bad)}
            with self.assertRaises(PermissionError):p.prove('forrageiras',good['expected_scope'],actor_cli=cli)
            signer.sign.assert_not_called()
    def test_tampered_signature_and_stateless_boundary(self):
        f,k=self.fixture('forrageiras');good=self.item(f,k)
        first=p.verify(**good,now=NOW)
        # The pure checker deliberately has no durable nonce ledger.
        # Future native coordinator must refuse replay; never treat this as authority.
        self.assertEqual(p.verify(**good,now=NOW+1),first)
        sig=good['proof']['signature']
        wrong=('0' if sig[0]!='0' else '1')+sig[1:]
        with self.assertRaises(PermissionError):
            p.verify(**dict(good,proof=dict(good['proof'],signature=wrong)),now=NOW)
    def test_per_proof_observation_does_not_widen_ttl(self):
        items=[]
        for i,role in enumerate(p.ASSIGNMENTS,1):
            f,k=self.fixture(role,i);f['issued']=NOW+i*10;f['expires']=NOW+i*10+30
            items.append(self.item(f,k))
        stamps=tuple(NOW+i*10+1 for i in range(1,8))
        with self.assertRaises(PermissionError):p.verify_batch(tuple(items),now=stamps[-1])
        matched=p.verify_batch(tuple(items),now=stamps[-1],observed=stamps)
        self.assertEqual(matched['verified'],7)
        later=tuple(t+1 for t in stamps)
        self.assertNotEqual(p.verify_batch(tuple(items),now=later[-1],observed=later)['receipt_sha256'],matched['receipt_sha256'])
        with self.assertRaises(PermissionError):p.verify_batch(tuple(items),now=stamps[-1],observed=tuple(reversed(stamps)))
    def test_batch_duplicate_and_mixed_run(self):
        fx=[self.fixture(role,i) for i,role in enumerate(p.ASSIGNMENTS,1)]
        items=[self.item(f,k) for f,k in fx]
        for field,value in [('pid',fx[0][0]['pid']),('challenge_nonce',fx[0][0]['challenge_nonce']),('session',fx[0][0]['session']),('run_id','5678')]:
            f,k=fx[1];alt=list(items);alt[1]=self.item(dict(f,**{field:value}),k)
            with self.assertRaises(PermissionError):p.verify_batch(tuple(alt),now=NOW)

if __name__=='__main__':unittest.main()
