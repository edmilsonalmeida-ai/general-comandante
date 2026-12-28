import copy,json,unittest
from eligibility26 import observe
USER="S-1-5-21-1-2-3-1001"
ADMIN="S-1-5-32-544"
SYSTEM="S-1-5-18"
OTHER="S-1-5-21-1-2-3-1002"
TRUSTED={USER,ADMIN,SYSTEM}
def fixture():
    a=[dict(kind="allow",sid=OTHER,mask=0x12019f,flags=0)]
    for sid,flags in [(USER,19),(ADMIN,19),(SYSTEM,19),(OTHER,19),(OTHER,27)]:
        a.append(dict(kind="allow",sid=sid,mask=0x1200a9,flags=flags))
    return (1,0x8404,False,USER,ADMIN,a)
class Tests(unittest.TestCase):
    def test_match_and_privacy(self):
        s=fixture(); before=copy.deepcopy(s); r=observe(s,TRUSTED)
        self.assertEqual(r["status"],"EXPLICIT_LEAF_SHAPE_MATCH_ONLY")
        self.assertEqual(s,before)
        self.assertFalse(r["repair_authorized"]); self.assertFalse(r["target_identity_verified"])
        self.assertFalse(r["effective_access_verified"])
        self.assertEqual(r["writes"],0)
        self.assertNotIn("S-1-",json.dumps(r)); self.assertNotIn("mask",json.dumps(r))
    def test_inherited_excess(self):
        s=fixture(); s[5][0]["mask"]=0x1200a9;s[5][-1]["mask"]=0x12019f
        self.assertEqual(observe(s,TRUSTED)["status"],"EXCESS_INHERITED_OR_PROPAGATING")
    def test_multiple_and_none(self):
        s=fixture();s[5][-1]["mask"]=0x12019f
        self.assertEqual(observe(s,TRUSTED)["excess_count"],2)
        s=fixture();s[5][0]["mask"]=0x1200a9
        self.assertEqual(observe(s,TRUSTED)["excess_count"],0)
    def test_zero_remainder(self):
        s=fixture();s[5][0]["mask"]=2
        self.assertEqual(observe(s,TRUSTED)["status"],"ZERO_REMAINDER_OUTSIDE_FIXTURE")
    def test_shape_and_types(self):
        s=fixture()
        for x in [(1,0x9404,*s[2:]),(True,*s[1:]),(1,0x8404,True,*s[3:]),None]:
            self.assertNotEqual(observe(x,TRUSTED)["status"],"EXPLICIT_LEAF_SHAPE_MATCH_ONLY")
        for k,v in [("flags",32),("mask",True),("sid","invalid"),("kind","deny")]:
            s=fixture();s[5][0][k]=v
            self.assertEqual(observe(s,TRUSTED)["status"],"ACE_UNPROVEN")
    def test_counts(self):
        s=fixture();s[5][-1]["flags"]=19
        self.assertEqual(observe(s,TRUSTED)["status"],"SHAPE_OUTSIDE_FIXTURE")
if __name__=="__main__":unittest.main()
