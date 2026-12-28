import unittest
from classify26 import classify,refuse
def c(ctl=0x9404,flags=0,rows=None,**kwargs):
    params=dict(revision=1,control=ctl,present=bool(ctl&4),nonnull=True,
        defaulted=bool(ctl&8),owner_trusted=True,entries=rows if rows is not None else
        [{'kind':'allow','flags':flags}])
    params.update(kwargs)
    return classify(**params)
class Tests(unittest.TestCase):
    def test_controls(self):
        for ctl,category in [(0x9404,'PROTECTED_FIXTURE_SHAPE_ONLY'),
            (0x9004,'PROTECTED_FIXTURE_SHAPE_ONLY'),(0x8404,'UNPROTECTED'),
            (0x9504,'PROTECTED_CONTROL_OUTSIDE_FIXTURE'),
            (0x900c,'PROTECTED_CONTROL_OUTSIDE_FIXTURE'),
            (0x9005,'PROTECTED_CONTROL_OUTSIDE_FIXTURE')]:
            with self.subTest(ctl=ctl):
                r=c(ctl);self.assertEqual(r['category'],category)
                self.assertIs(r['repair_authorized'],False)
        self.assertTrue(c(0x9005)['other_control_bits_present'])
        self.assertTrue(c(0x9504)['auto_inherit_requested'])
        self.assertTrue(c(0x900c)['defaulted'])
    def test_flags(self):
        r=c(rows=[{'kind':'allow','flags':0x1f},{'kind':'deny','flags':0x20}])
        self.assertEqual(r['category'],'PROTECTED_ACE_FLAGS_OUTSIDE_FIXTURE')
        self.assertEqual(r['unknown_flags_count'],1)
        self.assertEqual(r['nonzero_flags_count'],2)
        for k in ('inherited_count','child_inherit_count','inherit_only_count',
                  'no_propagate_count','allow_count','deny_count'):
            self.assertEqual(r[k],1)
    def test_failed_observations(self):
        for kw in [dict(revision=True),dict(revision=2),dict(control=-1),
                   dict(control=True),dict(control=1<<16),dict(present=False),
                   dict(nonnull=False),dict(defaulted=True),dict(owner_trusted=False),
                   dict(entries=[]),dict(entries=[{'kind':'callback','flags':0}]),
                   dict(entries=[{'kind':'allow','flags':True}]),
                   dict(entries=[{'kind':'allow','flags':256}]),
                   dict(entries=[{'kind':'allow','flags':0,'sid':'PRIVATE'}])]:
            with self.subTest(kw=kw):self.assertEqual(c(**kw),refuse())
    def test_no_private_output_or_permissions(self):
        r=c()
        self.assertTrue(set(r).isdisjoint({'path','sid','mask','control','flags','descriptor','aces','fileid'}))
        self.assertIs(r['repair_authorized'],False)
if __name__=='__main__':unittest.main()
