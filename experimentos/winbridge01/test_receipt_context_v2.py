"""Regression of the cross-instance replay found in review 8128869809."""
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from contract import request
from receipt_context_v2 import sign_receipt, verify, digest


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.pin = self.key.public_key().public_bytes_raw()
        self.job = request("g26-context", "independent_canary")
        self.ctx = dict(epoch="epoch-one", seal="a"*64, queue_instance="b"*64,
                        host="host-one", worker="lab-worker", lease_nonce="c"*64,
                        generation=1, fence=1)
        self.env = sign_receipt(self.key, self.job, self.ctx)
        self.snap = dict(id=self.job["id"], request_digest=self.job["request_digest"],
                         state="complete", context=dict(self.ctx),
                         receipt_digest=digest(self.env))

    def test_exact_context(self):
        self.assertEqual(verify(self.job,self.ctx,self.pin,self.env,self.snap),
                         "V2_CONTEXT_SIGNATURE_MATCH_ONLY")

    def test_cross_context_replay(self):
        for field, value in dict(epoch="epoch-two", seal="d"*64, queue_instance="e"*64,
                                 host="host-two", worker="lab-other", lease_nonce="f"*64,
                                 generation=2, fence=2).items():
            with self.subTest(field=field), self.assertRaises(PermissionError):
                context = dict(self.ctx, **{field:value})
                snapshot = dict(self.snap, context=context)
                verify(self.job,context,self.pin,self.env,snapshot)

    def test_other_key(self):
        other = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        with self.assertRaises(PermissionError):
            verify(self.job,self.ctx,other,self.env,self.snap)

    def test_snapshot_context_mismatch(self):
        with self.assertRaises(PermissionError):
            verify(self.job,self.ctx,self.pin,self.env,
                   dict(self.snap,context=dict(self.ctx,epoch="epoch-two")))

    def test_new_context_new_signature(self):
        new = dict(self.ctx, lease_nonce="d"*64)
        signed = sign_receipt(self.key,self.job,new)
        self.assertNotEqual(digest(signed),digest(self.env))
        self.assertEqual(verify(self.job,new,self.pin,signed,
            dict(self.snap,context=new,receipt_digest=digest(signed))),
            "V2_CONTEXT_SIGNATURE_MATCH_ONLY")

    def test_boolean_fence_denied(self):
        with self.assertRaises(PermissionError):
            verify(self.job,dict(self.ctx,fence=True),self.pin,self.env,self.snap)

    def test_forged_signature_even_matching_digest(self):
        forged = dict(self.env,signature="0"*128)
        with self.assertRaises(PermissionError):
            verify(self.job,self.ctx,self.pin,forged,dict(self.snap,receipt_digest=digest(forged)))

    def test_incomplete_or_missing_context(self):
        for snapshot in (dict(self.snap,state="uncertain"),
                         {k:v for k,v in self.snap.items() if k!="context"}):
            with self.assertRaises(PermissionError):
                verify(self.job,self.ctx,self.pin,self.env,snapshot)
