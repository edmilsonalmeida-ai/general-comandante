import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from types import SimpleNamespace
from core import p2_retention_inspect35 as i
class TestSummary(unittest.TestCase):
    def setUp(self):
        self.ident=((1,'fid'),((1,'dir'),))
        self.plan={'nonce':'f'*32,'sessions':{}}
        self.m={'plan':self.plan,'before':{},'identity':self.ident}
        for obj,name,value in ((i.r,'_recover',SimpleNamespace()),(i.r,'Retention',object()),(i.d,'plan',self.plan)):
            p=patch.object(obj,name,return_value=value);p.start();self.addCleanup(p.stop)
    def data(self,settled,claims,issued=0):
        rows=[({'role':i.d.expected(n)[0],'parameter':{'action':i.d.expected(n)[1]}},{} if n<settled else None) for n in range(claims)]
        return self.m,'f','ACTIVE','a'*64,({2:{}} if issued else {}),rows,settled<claims,None
    def run_data(self,x):
        return i.summarize(x,self.ident,{},now=datetime.now(timezone.utc))
    def test_valid_partial_cases(self):
        for settled,claims,issued in ((1,2,0),(2,2,0),(2,2,1),(2,3,1)):
            obj=self.run_data(self.data(settled,claims,issued))
            self.assertEqual((obj['settled'],obj['claims'],obj['issued']),(settled,claims,issued))
            self.assertFalse(obj['recovery_authorized']);self.assertEqual(obj['writes'],0)
    def test_refuse_bad_manifest_identity(self):
        self.m['identity']=[]
        with self.assertRaises(PermissionError):self.run_data(self.data(1,2))
    def test_refuse_claim_without_corresponding_progress(self):
        for args in ((1,3,0),(2,3,0),(2,4,0),(3,3,1),(1,2,1)):
            with self.subTest(args=args):
                # d.audit rejects put claim without issue; summarize should also.
                with self.assertRaises(PermissionError):self.run_data(self.data(*args))

    def test_real_sqlite_readonly_chain_changes_refused(self):
        import sqlite3,tempfile
        from pathlib import Path
        from core import p2_journal35 as j
        from core.ring9_runtime import digest
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture.sqlite'
            conn=sqlite3.connect(path)
            raw=j.pack(self.m); mpin=j.sha(raw); fence='f'*64
            chain=digest(['p2-retention-journal-v1',mpin,fence])
            conn.executescript(j.SCHEMA)
            for n in (0,1):
                role,action=i.d.expected(n)
                q={'action':action,'nonce':str(n),'request_sha256':str(n)}
                claim=j.pack({'ordinal':n,'role':role,'parameter':q,'challenge':None,'answer':None,'source':None})
                cp=digest([chain,j.sha(claim)])
                if n==0:
                    res=j.pack({});rp=j.sha(res);chain=digest([cp,rp]);fin=chain
                else:res=rp=fin=None
                conn.execute('INSERT INTO operation VALUES(?,?,?,?,?,?,?,?)',(n,str(n),str(n),claim,cp,res,rp,fin))
            conn.execute('INSERT INTO control VALUES(1,?,?,?,?,?,NULL,NULL,NULL)',(raw,mpin,fence,'ACTIVE',chain))
            conn.commit();conn.close()
            before=path.read_bytes()
            with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as ro:
                ro.execute('PRAGMA query_only=ON')
                x=self.run_data(i.d.audit(ro))
                self.assertTrue(x['pending'])
                self.assertEqual((x['claims'],x['settled']),(2,1))
                with self.assertRaises(sqlite3.OperationalError):ro.execute('DELETE FROM operation')
            self.assertEqual(path.read_bytes(),before)
            with sqlite3.connect(path) as rw:rw.execute("UPDATE operation SET claim_hash='tampered' WHERE ordinal=1")
            with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as ro:
                with self.assertRaises(PermissionError):i.d.audit(ro)
