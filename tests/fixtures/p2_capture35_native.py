"""Disposable P2 PostgreSQL extension for existing ring9 fixture only.
All signers are temporary synthetic fixture keys; no live identities, DB URL,
secrets, or operator. In-memory admission is NOT a durable/real-world ledger.
"""
from datetime import datetime, timezone
from secrets import token_hex
from uuid import uuid4
from unittest.mock import patch
from core import p2_delivery35 as p
from core.p2_capture35 import capture_once
from core.p2_delivery_actor35 import LocalScope,make_answer
from core.colony_postgres_broker import sign
from core.ring9_host_readback import LOCK_QUERY
from core.ring9_runtime import ROLES,digest

def exercise(test,host,broker,ring,fixture,verified_snapshot):
    before=verified_snapshot()
    test.assertEqual({k:len(before[k]) for k in p.BASE},p.BASE)
    pin=digest(sorted(before['receipts'],key=lambda r:r['receipt_id']))
    # Test-only pin of synthetic, independently read database. Real live pins
    # in p2_delivery35 are untouched; no arbitrary pin is accepted by production.
    with patch.object(p,'BASE_RECEIPTS',pin),patch.object(p,'OLD_RECEIPT_PIN',before['old_receipt_digest']):
        c=p.Cycle(ring,token_hex(16),{r:str(uuid4()) for r in ROLES})
        p.validate_start(c,before)
        operations={};attempts={};used=frozenset();issued=set()
        for r in ('micelio',)+p.LEARNERS:
            operations[r]=[]; prior=();raw=None
            if r=='micelio':raw=p.lesson_bytes()
            local=LocalScope(c.id,r,ring.member(r),c.sessions[r])
            def call(action,args,admit_extra=None):
                test.assertTrue(host.autocommit and host.execute(LOCK_QUERY).fetchone()==(True,))
                request=sign(fixture.keys[r],ring.seal,ring.member(r),c.sessions[r],action,args)
                def admit(parameter):
                    p._scope(c,r,parameter,action,args)
                    if admit_extra is not None:admit_extra(parameter)
                    return True
                out=capture_once(broker,request,admit)
                test.assertTrue(host.autocommit and host.execute(LOCK_QUERY).fetchone()==(True,))
                operations[r].append((out['parameter'],out['result']))
                return out
            prefix=p.steps(c,r,{s:{} for s in p.STAGES})[:-3]
            for action,args in prefix:
                if action in ('ack','put_memory'):test.assertEqual(raw,p.lesson_bytes())
                out=call(action,args)
                if action=='read_messages':
                    exact=p._target_delivery(c,r,out['parameter'],out['result'])
                    raw=p.resolve_one_delivery(c,r,out['parameter'],out['result'],lambda sc:sc==exact)
            for stage in p.STAGES:
                # Prospectively issue a unique fixture challenge immediately before
                # the worker receives it. Persistent live admission remains open.
                test.assertNotIn((r,stage),issued);issued.add((r,stage))
                challenge=c.challenge(r,stage,datetime.now(timezone.utc))
                answer,args=make_answer(local,challenge,raw)
                attempts[(r,stage)]=(challenge,answer,raw)
                grades=[]
                def admit_answer(parameter):
                    grade,want=p.verify_signed_answer(c,r,challenge,answer,raw,parameter,
                            now=datetime.now(timezone.utc),prior=prior,used_ids=used)
                    test.assertEqual(want,args);grades.append(grade)
                call('put_memory',args,admit_answer)
                test.assertEqual(len(grades),1)
                prior+=(grades[0],);used|={grades[0].assessment_id}
            call('close',{})
        after=verified_snapshot()
        result=p.verify_delta(c,before,after,operations,attempts)
        test.assertEqual(result['status'],'P2_TECHNICAL_CYCLE1_READBACK_MATCH')
        test.assertEqual({k:result[k] for k in p.DELTA},p.DELTA)
        test.assertEqual(result['assessments'],18)
        test.assertEqual(len(used),18)
        test.assertEqual(len(after['receipts']),231)
        test.assertEqual(after['old_receipt_count'],77)
        test.assertFalse(result['retention_proven']);test.assertFalse(result['semantic_learning_proven'])
        with test.assertRaises(PermissionError):p.validate_start(c,after)
    print('P2_NATIVE_DISPOSABLE_FIXTURE_PASS sessions=9 receipts=69 messages=8 acks=8 memories=27 assessments=18 gen2_prior=162 gen1=77 providers=0 capture=verified')
