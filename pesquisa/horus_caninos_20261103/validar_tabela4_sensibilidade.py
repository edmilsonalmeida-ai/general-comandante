"""HÓRUS: conferência independente da Tabela 4 e sensibilidade leave-one-out.
Transcrição independente da tabela de Manthi, Plavcan & Ward (2012).
https://www.scielo.org.za/img/revistas/sajs/v108n3-4/12t04.jpg
Valores publicados (mm), não estimativas nem dados simulados.
"""
import csv, json, pathlib, statistics
DATA=pathlib.Path(__file__).resolve().parent/"tabela4_manthi2012.csv"
EXPECTED={
("maxillary","Australopithecus afarensis"):[("A.L. 199-1",9.2),("A.L. 200-1a",12.7),("A.L. 333-2",10.2),("A.L. 333X-3",15.4),("A.L. 400-1b",12.5),("LH 3",14.2),("LH 5",10.6),("LH 6",14.0)],
("maxillary","Australopithecus anamensis"):[("KNM-KP 35839",15.2)],
("mandibular","Australopithecus afarensis"):[("A.L. 198-1",10.9),("A.L. 333-90",11.5),("A.L. 333w-58",17.0),("A.L. 400-1a",12.0),("LH 3",13.3),("BMNH 18773",14.0)],
("mandibular","Australopithecus anamensis"):[("KNM-ER 30731",10.0),("KNM-KP 29284",14.1),("KNM-KP 29286",14.5),("KNM-KP 47953",15.7)]
}
assert sum(len(v) for v in EXPECTED.values())==19
with DATA.open(encoding="utf-8",newline="") as f:rows=list(csv.DictReader(f))
observed={(r["jaw"],r["taxon"],r["specimen_id"]):float(r["crown_height_mm"]) for r in rows}
expected={(jaw,taxon,specimen):height for (jaw,taxon), vals in EXPECTED.items() for specimen,height in vals}
assert len(rows)==len(observed)==len(expected)==19
errors=[{"key":list(k),"expected":v,"observed":observed.get(k)} for k,v in expected.items() if observed.get(k)!=v]
assert not errors,f"Publicado versus CSV: {errors}"
assert set(observed)==set(expected)
a=[v for _,v in EXPECTED[("mandibular","Australopithecus anamensis")]]
b=[v for _,v in EXPECTED[("mandibular","Australopithecus afarensis")]]
difference=statistics.mean(a)-statistics.mean(b)
loo=[]
for label,arr in [("anamensis",a),("afarensis",b)]:
 for i,val in enumerate(arr):
  aa=a[:]; bb=b[:]
  (aa if label=="anamensis" else bb).pop(i)
  loo.append({"species":label,"removed_mm":val,"difference_mm":round(statistics.mean(aa)-statistics.mean(bb),6)})
lo,hi=min(x["difference_mm"] for x in loo),max(x["difference_mm"] for x in loo)
report={
 "publication":"Manthi et al. South African Journal of Science 2012",
 "doi":"10.4102/sajs.v108i3/4.724",
 "source":"https://www.scielo.org.za/img/revistas/sajs/v108n3-4/12t04.jpg",
 "validated_original_entries":19,"independent_transcription_mismatches":len(errors),
 "main_mandibular_difference_mm":round(difference,6),
 "leave_one_out_count":len(loo),"loo_min_mm":lo,"loo_max_mm":hi,
 "loo_sign_changes":(lo<0<hi),
 "loo_results":loo,
 "interpretation":"Medição original validada, mas efeito de diferença de média é instável sob retirada de um fóssil. Não inferir causa genética, seleção ou filogenia de 10 alturas.",
 "notes":["Comparação de apenas alturas mandibulares","Sem controle de desgaste/sexo/filogenia","Dados não aleatórios","Não é evidência de ausência de mudanças em outras dimensões"]
}
print(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True))
