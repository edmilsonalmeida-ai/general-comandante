"""Disposable native PG P2 journal fixture. Synthetic signers, not real agents."""
from pathlib import Path
from tempfile import TemporaryDirectory
from secrets import token_hex
from uuid import uuid4
from unittest.mock import patch
from core import p2_delivery35 as p
from core import p2_journal35 as j
from core.p2_delivery_actor35 import LocalScope,make_answer
from core.colony_postgres_broker import sign
from core.ring9_host_readback import LOCK_QUERY
from core.ring9_runtime import ROLES,digest

def exercise(test,host,broker,ring,fixture,verified_snapshot):
    before=verified_snapshot()
    test.assertEqual({k:len(before[k]) for k in p.BASE},p.BASE)
    pin=digest(sorted(before['receipts'],key=lambda r:r['receipt_id']))
    # Test fixture only; never alter or recalculate a live historical pin.
    with patch.object(p,'BASE_RECEIPTS',pin),patch.object(p,'OLD_RECEIPT_PIN',before['old_receipt_digest']), TemporaryDirectory(prefix='p2-journal-native-') as tmp:
        c=p.Cycle(ring,token_hex(16),{r:str(uuid4()) for r in ROLES})
        path=Path(tmp)/j.FILENAME
        def lease():return host.autocommit and host.execute(LOCK_QUERY).fetchone()==(True,)
        journal=j.Journal.create(path,c,before,lease)
        test.assertTrue(journal.assert_cycle(c,before))
        for r in ('micelio',)+p.LEARNERS:
            raw=None; local=LocalScope(c.id,r,ring.member(r),c.sessions[r])
            def call(action,args,attempt=None):
                test.assertTrue(lease())
                request=sign(fixture.keys[r],ring.seal,ring.member(r),c.sessions[r],action,args)
                out=journal.perform(broker,request,r,attempt)
                test.assertTrue(lease())
                return out
            prefix=p.steps(c,r,{s:{} for s in p.STAGES})[:-3]
            for action,args in prefix:
                if action in ('ack','put_memory'):test.assertEqual(raw,p.lesson_bytes())
                out=call(action,args)
                if r=='micelio' and action=='open':
                    test.assertTrue(journal.authorize_origin());raw=p.lesson_bytes()
                if action=='read_messages':
                    raw=p.resolve_one_delivery(c,r,out['parameter'],out['result'],journal.authorize_content)
            for stage in p.STAGES:
                challenge=journal.issue(r,stage)  # durable before actor receives it
                answer,args=make_answer(local,challenge,raw)
                call('put_memory',args,(challenge,answer,raw))
            call('close',{})
        after=verified_snapshot()
        result=journal.finish(after)
        test.assertEqual(result['status'],'P2_TECHNICAL_CYCLE1_READBACK_MATCH')
        test.assertEqual({k:result[k] for k in p.DELTA},p.DELTA)
        test.assertEqual(result['assessments'],18);test.assertEqual(len(after['receipts']),231)
        test.assertEqual(after['old_receipt_count'],77);test.assertFalse(result['retention_proven'])
        status=j.inspect(path)
        test.assertEqual((status['status'],status['settled'],status['issued'],status['pending']),('COMPLETE',69,18,False))
        with test.assertRaises((FileExistsError,PermissionError)):j.Journal.create(path,c,before,lease)
        with test.assertRaises(PermissionError):p.validate_start(c,after)
    print('P2_PRIVATE_JOURNAL_NATIVE_FIXTURE_PASS sessions=9 receipts=69 messages=8 acks=8 memories=27 assessments=18 gen2_prior=162 gen1=77 providers=0 journal=durable')
