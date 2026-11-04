"""Reanalysis of ALL 19 published Manthi 2012 Table 4 entries (not all known fossils).
DOI: 10.4102/sajs.v108i3/4.724. Image transcription requires second review.
No ancient DNA, clinical data or molecular causality are analyzed.
"""
import csv
import itertools
import json
import pathlib
import statistics
from collections import Counter
BASE=pathlib.Path(__file__).resolve().parent
DATA=BASE/"tabela4_manthi2012.csv"
DOI="10.4102/sajs.v108i3/4.724"
SPECIES=("Australopithecus afarensis","Australopithecus anamensis")
EXPECTED={
 ("Australopithecus afarensis","maxillary"):8,
 ("Australopithecus anamensis","maxillary"):1,
 ("Australopithecus afarensis","mandibular"):6,
 ("Australopithecus anamensis","mandibular"):4
}
def load_rows(path=DATA):
 with open(path,encoding="utf-8",newline="") as f:
  rows=list(csv.DictReader(f))
 keys={"specimen_id","taxon","jaw","crown_height_mm","apical_wear","source_table","source_doi"}
 if not rows or set(rows[0])!=keys: raise ValueError("schema")
 if len(rows)!=19: raise ValueError("missing_published_table4_records")
 if Counter((r["taxon"],r["jaw"]) for r in rows)!=EXPECTED: raise ValueError("wrong_taxon_jaw_counts")
 if len({(r["specimen_id"],r["jaw"]) for r in rows})!=19: raise ValueError("duplicate_specimen_jaw")
 for r in rows:
  if not 5<=float(r["crown_height_mm"])<=35: raise ValueError("unrealistic_height")
  if not r["apical_wear"] or r["source_table"]!="Table 4" or r["source_doi"]!=DOI: raise ValueError("missing_provenance")
 return rows
def exact_test(a,b):
 vals=list(a)+list(b); n1=len(a); observed=statistics.mean(a)-statistics.mean(b)
 n=extreme=0
 for indices in itertools.combinations(range(len(vals)),n1):
  ix=set(indices)
  x=[v for i,v in enumerate(vals) if i in ix]
  y=[v for i,v in enumerate(vals) if i not in ix]
  n+=1
  if abs(statistics.mean(x)-statistics.mean(y))>=abs(observed)-1e-12: extreme+=1
 return {"mean_diff_mm":round(observed,6),"enumerated_labelings":n,"extreme_labelings":extreme,"p_two_sided_exact":round(extreme/n,6)}
def analyze(rows):
 groups={}
 for key in EXPECTED:
  v=[float(r["crown_height_mm"]) for r in rows if (r["taxon"],r["jaw"])==key]
  groups["|".join(key)]={"n":len(v),"mean_mm":round(statistics.mean(v),6),"min_mm":min(v),"max_mm":max(v)}
 a=[float(r["crown_height_mm"]) for r in rows if (r["taxon"],r["jaw"])==(SPECIES[1],"mandibular")]
 b=[float(r["crown_height_mm"]) for r in rows if (r["taxon"],r["jaw"])==(SPECIES[0],"mandibular")]
 return {"status":"REANALYSIS_OF_TABLE4_ONLY","rows_total":len(rows),"source_doi":DOI,"groups":groups,
         "mandibular_exact_permutation":exact_test(a,b),
         "warnings":["SEX_UNKNOWN","WEAR_NOT_CORRECTED","NONRANDOM_FOSSIL_SAMPLE","PHYLOGENY_NOT_MODELED","NOT_ALL_AVAILABLE_FOSSILS","SECOND_TRANSCRIPTION_REVIEW_REQUIRED"],
         "interpretation":"Descriptive-only; exact permutations assume exchangeability. Cannot identify causal gene, first evolutionary trigger or ancestor-descendant relationship."}
def selftest():
 import tempfile
 rows=load_rows(); checks=[]
 def ck(name,ok):
  assert ok,name
  checks.append(name)
 ck("all_19_entries",len(rows)==19)
 ck("four_groups",len(EXPECTED)==4)
 ck("unique_tooth_records",len({(r["specimen_id"],r["jaw"]) for r in rows})==19)
 ck("doi_present",all(r["source_doi"]==DOI for r in rows))
 ck("no_missing_heights",all(r["crown_height_mm"] for r in rows))
 ck("wear_fields_populated",all(r["apical_wear"] for r in rows))
 ck("n1_upper_anamensis",sum(r["taxon"]==SPECIES[1] and r["jaw"]=="maxillary" for r in rows)==1)
 out=analyze(rows)
 ck("all_210_permutations",out["mandibular_exact_permutation"]["enumerated_labelings"]==210)
 ck("knm_kp_47953_value", [r["crown_height_mm"] for r in rows if r["specimen_id"]=="KNM-KP 47953"]==["15.7"])
 for name,mutation in [
  ("reject_missing_row",lambda x:x.pop()),
  ("reject_duplicate",lambda x:x.__setitem__(18,dict(x[0]))),
  ("reject_false_doi",lambda x:x[0].__setitem__("source_doi","fabricated")),
  ("reject_empty_wear",lambda x:x[0].__setitem__("apical_wear","")),
  ("reject_wrong_jaw",lambda x:x[0].__setitem__("jaw","mandibular")),
  ("reject_outlier",lambda x:x[0].__setitem__("crown_height_mm","120"))
 ]:
  bad=[dict(r) for r in rows]; mutation(bad)
  with tempfile.NamedTemporaryFile("w",suffix=".csv",encoding="utf-8",newline="",delete=False) as f:
   p=pathlib.Path(f.name);writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(bad)
  try:
   try:load_rows(p)
   except (ValueError,KeyError):ck(name,True)
   else:ck(name,False)
  finally:p.unlink()
 return checks
if __name__=="__main__":
 checks=selftest(); result=analyze(load_rows());result["tests"]={"passed":len(checks),"failed":0,"names":checks}
 print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))
