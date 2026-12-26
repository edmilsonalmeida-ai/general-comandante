import unittest, json, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
from core.p2_assessment35 import *
from core.p2_solver35 import solve, LESSON_PIN

DT=datetime(2026,12,26,18,35,tzinfo=timezone.utc)

def fixture_answer(c):
    d=lesson()
    return {'municipality':d['municipality'],'year':d['year'],'unit':d['unit'],'table':d['table'],
            'variable':d['variable'],'difference_people':c['question']['benchmark_hypothetical_people']-d['population'],'scope':d['scope']}

def fixture(role='general'):
    c=make_challenge(role,'comprehension','a'*32,DT)
    g=verify_answer(c,fixture_answer(c),lesson(),role=role,actor='actor1',session='session1',now=DT,prior=(),used_ids=frozenset())
    p=make_challenge(role,'practice','b'*32,DT+timedelta(seconds=1))
    h=verify_answer(p,fixture_answer(p),lesson(),role=role,actor='actor1',session='session2',now=DT+timedelta(seconds=1),prior=(g,),used_ids=frozenset({g.assessment_id}))
    return g,h

class P2AssessmentTests(unittest.TestCase):
    def test_nine_distinct_per_stage_and_per_role_across_three_stages(self):
        answers=set(); ids=set()
        for i,r in enumerate(ROLES):
            prior=(); used=frozenset()
            for j,s in enumerate(STAGE_ORDER):
                t=DT+timedelta(seconds=(0,1,3600)[j])
                c=make_challenge(r,s,format(10*i+j,'032x'),t)
                self.assertNotIn('answer',c); self.assertNotIn('difference_people',c['question'].keys())
                a=solve(c,lesson())
                self.assertEqual(a,fixture_answer(c))
                g=verify_answer(c,a,lesson(),role=r,actor='actor'+str(i),session='session'+str(j),now=t,prior=prior,used_ids=used)
                prior+= (g,);used|={g.assessment_id}
                self.assertNotIn(g.answer_sha256,answers); answers.add(g.answer_sha256)
                self.assertNotIn(g.assessment_id,ids);ids.add(g.assessment_id)
        self.assertEqual(len(ids),27)
    def test_actor_pin_matches_lesson(self):
        self.assertEqual(digest(lesson()),LESSON_PIN)
        c=make_challenge('ciencias','practice','d'*32,DT)
        with self.assertRaises(ValueError): solve(c,dict(lesson(),population=85147))
    def test_child_process_solves_without_expected_answer(self):
        root=str(Path(__file__).resolve().parents[1])
        c=make_challenge('ciencias','practice','d'*32,DT)
        payload={'challenge':c,'lesson':lesson()}
        code=("import sys,json;sys.path.insert(0,sys.argv[1]);"
              "from core.p2_solver35 import solve;"
              "p=json.load(sys.stdin); print(json.dumps(solve(p['challenge'],p['lesson'])))")
        child=subprocess.run([sys.executable,'-I','-B','-c',code,root],
                             input=json.dumps(payload),text=True,capture_output=True,check=True,timeout=10)
        self.assertEqual(json.loads(child.stdout),fixture_answer(c))
    def test_source_negative_and_numeric_types(self):
        c=make_challenge('general','comprehension','a'*32,DT)
        for k,v in [('year',2023),('year',2022.0),('municipality',5103403),('unit','Families'),('sidra','https://example.org'),('population',85147),('source_run',1),('comparison_ref_ibge','sha256:'+'0'*64),('raw_sha256_sidra','0'*64),('scope','CURRENT')]:
            src={**lesson(),k:v}
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):
                verify_answer(c,fixture_answer(c),src,role='general',actor='actor1',session='s1',now=DT,prior=(),used_ids=frozenset())
    def test_replay_swap_and_tampered_challenge(self):
        c=make_challenge('general','comprehension','a'*32,DT)
        for kw,cc in [({'used_ids':frozenset({c['assessment_id']})},c),({'role':'micelio'},c),({},dict(c,version=2)),({},dict(c,source_digest='0'*64)),({},dict(c,question={**c['question'],'benchmark_hypothetical_people':1}))]:
            args=dict(role='general',actor='actor1',session='s1',now=DT,prior=(),used_ids=frozenset());args.update(kw)
            with self.assertRaises(ValueError): verify_answer(cc,fixture_answer(c),lesson(),**args)
    def test_wrong_answer_and_extra_field(self):
        c=make_challenge('general','comprehension','a'*32,DT)
        for a in [dict(fixture_answer(c),difference_people=14855),dict(fixture_answer(c),difference_people=14854.0),dict(fixture_answer(c),year=2026),dict(fixture_answer(c),error='timeout'),{'ok':False},None]:
            with self.assertRaises(ValueError): verify_answer(c,a,lesson(),role='general',actor='actor1',session='s1',now=DT,prior=(),used_ids=frozenset())
    def test_retention_early_same_runtime_wrong_actor_missing_stage(self):
        g,h=fixture(); used=frozenset({g.assessment_id,h.assessment_id})
        for delay,session,actor,prior in [(3599,'session3','actor1',(g,h)),(3600,'session1','actor1',(g,h)),(3600,'session3','actor2',(g,h)),(3600,'session3','actor1',(g,))]:
            t=DT+timedelta(seconds=delay); c=make_challenge('general','retention','c'*32,t)
            with self.assertRaises(ValueError): verify_answer(c,fixture_answer(c),lesson(),role='general',actor=actor,session=session,now=t,prior=prior,used_ids=used)
    def test_future_or_expired(self):
        c=make_challenge('general','comprehension','a'*32,DT)
        for now in [DT-timedelta(seconds=1),DT+timedelta(minutes=16)]:
            with self.assertRaises(ValueError): verify_answer(c,fixture_answer(c),lesson(),role='general',actor='actor1',session='s1',now=now,prior=(),used_ids=frozenset())
