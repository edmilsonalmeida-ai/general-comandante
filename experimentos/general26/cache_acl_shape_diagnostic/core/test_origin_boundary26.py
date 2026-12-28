import copy,json,unittest
from origin_boundary26 import classify_sources
USER="S-1-5-21-1-2-3-1001"
ADMIN="S-1-5-32-544"
SYSTEM="S-1-5-18"
GROUP="S-1-5-21-1-2-3-1002"
OTHER="S-1-5-21-1-2-3-1003"
TRUSTED={USER,ADMIN,SYSTEM}
def fixture():
    aces=[dict(kind="allow",sid=OTHER,mask=0x12019f,flags=3)]
    for sid,mask,flags in [(USER,0x1f01ff,19),(ADMIN,0x1f01ff,19),(SYSTEM,0x1f01ff,19),(GROUP,0x12019f,16),(GROUP,0x12019f,25)]:
        aces.append(dict(kind="allow",sid=sid,mask=mask,flags=flags))
    return aces,[(0,None)]+[(1,"C:\\")]*5
class Tests(unittest.TestCase):
    def test_boundary(self):
        a,s=fixture();before=copy.deepcopy(a)
        r=classify_sources(a,TRUSTED,s)
        self.assertEqual(r["status"],"VOLUME_ORIGIN_OUTSIDE_REPAIR_SCOPE")
        self.assertEqual(r["excess_origins"],dict(explicit=1,inherited_volume=2,unknown=0))
        self.assertEqual(a,before)
        self.assertFalse(r["repair_authorized"]);self.assertFalse(r["race_exclusion_proven"])
        self.assertEqual(r["writes"],0)
        for secret in ("S-1-","C:\\\\","mask"):
            self.assertNotIn(secret,json.dumps(r))
    def test_unknown(self):
        for source in [(-1,None),(1,None),(1,"D:\\"),(2,"C:\\"),(0,None),(True,"C:\\"),(1,"C:\\other")]:
            a,s=fixture();s[4]=source
            self.assertEqual(classify_sources(a,TRUSTED,s)["status"],"ORIGIN_UNPROVEN")
    def test_trusted_origin_unknown(self):
        for idx in (1,2,3):
            for source in [(-1,None),(1,None),(0,None),(2,"C:\\"),(1,"D:\\")]:
                a,s=fixture();s[idx]=source
                self.assertEqual(classify_sources(a,TRUSTED,s)["status"],"ORIGIN_UNPROVEN")
    def test_explicit_mismatch(self):
        a,s=fixture();s[0]=(1,"C:\\")
        self.assertEqual(classify_sources(a,TRUSTED,s)["status"],"ORIGIN_UNPROVEN")
    def test_malformed(self):
        a,s=fixture()
        for bad in [None,[],s[:-1]]:
            self.assertEqual(classify_sources(a,TRUSTED,bad)["status"],"ORIGIN_UNPROVEN")
        for field,val in [("mask",True),("flags",32),("sid","bad"),("kind","deny")]:
            a,s=fixture();a[0][field]=val
            self.assertEqual(classify_sources(a,TRUSTED,s)["status"],"ORIGIN_UNPROVEN")
    def test_changed_excess(self):
        a,s=fixture();a[4]["mask"]=0x1200a9
        self.assertEqual(classify_sources(a,TRUSTED,s)["status"],"ORIGIN_UNPROVEN")
if __name__=="__main__":unittest.main()
