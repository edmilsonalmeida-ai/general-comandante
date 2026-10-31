"""GENERAL-HÓRUS L4: subset CI sintético. Zero dados pessoais; zero rede."""
import hashlib
import json
import unittest

REALMS={'GENERAL','HORUS','COORDIA'}
class NoGo(PermissionError): pass

def gate(origin,destination,kind='SYNTHETIC',chamber='GENERAL',approved=True):
    if origin not in REALMS or destination not in REALMS:raise NoGo('unknown realm')
    if 'COORDIA' in {origin,destination} and origin!=destination:raise NoGo('cross realm')
    if chamber=='COORDIA' and origin!='COORDIA':raise NoGo('foreign chamber')
    if kind!='SYNTHETIC' or not approved:raise NoGo('sensitive/unauthorized')
    return True

def science(points,refs):
    if len(points)<2 or not refs or any(not p.get('source') or not p.get('unit') for p in points):return {'state':'NO_GO'}
    if len({p['unit'] for p in points})!=1:return {'state':'NO_GO'}
    a=sorted(points,key=lambda p:p['date'])
    return {'state':'REVIEW','delta':a[-1]['value']-a[0]['value'],'contrary':['method','biology']}

def engineer(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def audit(science_result, peer_reviewed):
    return 'PASS_LAB' if science_result.get('state')=='REVIEW' and science_result.get('contrary') and peer_reviewed else 'NO_GO'

class Mycelio:
    def __init__(self):self.memory=[]
    def learn(self,realm,decision,proof,dataset='SYNTHETIC'):
        if realm!='GENERAL' or decision!='PASS_LAB' or dataset!='SYNTHETIC':raise NoGo('memory forbidden')
        self.memory.append({'proof':proof,'realm':'GENERAL'})
    def export(self,realm):
        if realm!='GENERAL':raise NoGo('no CoorDIA export')
        return list(self.memory)

class TestSuperLabL4(unittest.TestCase):
    def test_cross_boundary_blocked(self):
        for src,dst in [('GENERAL','COORDIA'),('COORDIA','GENERAL'),('HORUS','COORDIA'),('COORDIA','HORUS')]:
            with self.subTest(src=src,dst=dst),self.assertRaises(NoGo):gate(src,dst)
    def test_no_foreign_chambers(self):
        with self.assertRaises(NoGo):gate('GENERAL','HORUS',chamber='COORDIA')
    def test_unknown_realms_fail_closed(self):
        with self.assertRaises(NoGo):gate('GENERAL','UNKNOWN')
    def test_real_genome_rejected(self):
        for classification in ['DNA','REAL','EXAME','DICOM','CREDENCIAL']:
            with self.subTest(classification=classification),self.assertRaises(NoGo):gate('GENERAL','HORUS',kind=classification)
    def test_explicit_approval_required(self):
        with self.assertRaises(NoGo):gate('GENERAL','HORUS',approved=False)
    def test_synthetic_allowed(self):self.assertTrue(gate('GENERAL','HORUS'))
    def test_science_requires_provenance(self):
        self.assertEqual(science([{'date':'2021','value':1,'unit':'u','source':''},{'date':'2022','value':2,'unit':'u','source':'lab'}],['ref'])['state'],'NO_GO')
    def test_science_requires_references(self):
        self.assertEqual(science(self.points(),[])['state'],'NO_GO')
    def test_science_checks_units(self):
        p=self.points();p[1]['unit']='mg/dL';self.assertEqual(science(p,['ref'])['state'],'NO_GO')
    def test_science_counterhypotheses(self):
        self.assertTrue(science(self.points(),['ref'])['contrary'])
    def test_engineering_sha_is_deterministic(self):
        self.assertEqual(engineer({'a':1,'b':2}),engineer({'b':2,'a':1}))
    def test_audit_rejects_unreviewed_literature(self):
        self.assertEqual(audit(science(self.points(),['ref']),False),'NO_GO')
    def test_mycelio_rejects_coordia(self):
        with self.assertRaises(NoGo):Mycelio().learn('COORDIA','PASS_LAB','hash')
    def test_mycelio_rejects_unreviewed_learning(self):
        with self.assertRaises(NoGo):Mycelio().learn('GENERAL','NO_GO','hash')
    def test_mycelio_rejects_real_learning(self):
        with self.assertRaises(NoGo):Mycelio().learn('GENERAL','PASS_LAB','hash','REAL')
    def test_mycelio_no_coordia_export(self):
        with self.assertRaises(NoGo):Mycelio().export('COORDIA')
    def test_autonomous_science_engineering_audit_memory(self):
        s=science(self.points(),['peer reviewed source']); h=engineer(s); decision=audit(s,True)
        m=Mycelio();m.learn('GENERAL',decision,h);self.assertEqual(len(m.memory),1)
    @staticmethod
    def points():return [{'date':'2024','value':100,'unit':'u/L','source':'synthetic-a'}, {'date':'2025','value':110,'unit':'u/L','source':'synthetic-b'}]

if __name__=='__main__':unittest.main(verbosity=2)
