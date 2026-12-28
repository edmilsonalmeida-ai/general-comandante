import copy,unittest
import atomic_route_d3 as d
from dev05_fixture import DOMAIN,REVISION,VOCAB,cases,raw,sha
# Hand-authored decisions and exact n/deficit outside engine.
EXPECTED=[
 (["sustentada","sustentada","unidade","sustentada"],4,4),
 (["periodo","sustentada","unidade","sustentada"],5,5),
 (["sustentada","sustentada","territorio","periodo"],1,1),
 (["sustentada","sustentada","sustentada","periodo"],7,4),
 (["sustentada","sustentada","sustentada","territorio"],7,11),
 (["sustentada","sustentada","unidade","territorio"],8,6),
 (["sustentada","sustentada","sustentada","periodo"],12,2),
 (["variavel","sustentada","sustentada","periodo"],14,3)]
PAIRS=[(0,"periodo"),(2,"territorio"),(2,"unidade"),(0,"variavel")]
def invoke(b,v=None,**kw):
    br=raw(b);vr=raw(VOCAB if v is None else v)
    args=dict(trusted_bundle_sha256=sha(br),trusted_vocabulary_sha256=sha(vr),
              trusted_domain=DOMAIN,trusted_revision=REVISION);args.update(kw)
    return d.run(br,vr,**args)
def base():return copy.deepcopy(cases()[0][1])
def vocab():return copy.deepcopy(VOCAB)

class Tests(unittest.TestCase):
    def refused(self,b,reason,v=None,**kw):
        o=invoke(b,v,**kw);self.assertEqual(o["status"],"ABSTAIN_CLOSED_DOMAIN_ONLY")
        self.assertEqual(o["reason"],reason);self.assertNotIn("minimo",o)
    def test_eight_fresh(self):
        results=[];correct=0;num=0
        for (label,b),(wanted,m,deficit) in zip(cases(),EXPECTED):
            o=invoke(b);self.assertEqual(o["status"],"RULE_BASED_CLOSED_DOMAIN_ONLY",label)
            self.assertEqual(o["vocabulary_sha256"],sha(raw(VOCAB)))
            self.assertEqual(o["raw_input_sha256"],sha(raw(b)))
            self.assertEqual(o["vocabulary_revision"],REVISION)
            self.assertFalse(o["semantic_learning_proven"])
            self.assertFalse(o["model_only_semantic_merit_proven"])
            self.assertEqual((o["model_calls"],o["provider_calls"]),(0,0))
            correct+=sum(a==b for a,b in zip(o["decisoes"],wanted))
            num+=(o["minimo"],o["deficit"])==(m,deficit)
            results.append(o["decisoes"])
        inv=0
        for j,(index,axis) in enumerate(PAIRS):
            a,b=results[2*j:2*j+2]
            inv+=({a[index],b[index]}=={"sustentada",axis} and
                 all(a[i]==b[i] for i in range(4) if i!=index))
        self.assertEqual((len(results),correct,num,inv),(8,32,8,4))
        print(f"DEV05_CLOSED_RULE format={len(results)}/8 decisions={correct}/32 numeric={num}/8 pairs={inv}/4 model_calls=0 provider_calls=0")
    def test_alias_resolution(self):
        o=invoke(base());self.assertEqual(o["atomic_resolutions"][1]["extracted_atom"],"armazem-azul")
        self.assertEqual(o["atomic_resolutions"][1]["canonical_atom"],"deposito-azul")
        self.assertEqual(o["atomic_resolutions"][2]["canonical_atom"],"sacola")
        self.assertEqual(o["decisoes"][2],"unidade")
    def test_unknown_claim(self):
        b=base();b["claims"][3]["text"]="O indicador mede anotações singulares."
        self.refused(b,"CLAIM_UNKNOWN_ATOM")
    def test_qualifier_somente(self):
        b=base();b["claims"][3]["text"]="O indicador mede somente fichas virtuais."
        self.refused(b,"QUALIFIED_OR_MULTI_INTENT")
    def test_qualifier_quase(self):
        b=base();b["claims"][3]["text"]="O indicador mede quase fichas virtuais."
        self.refused(b,"QUALIFIED_OR_MULTI_INTENT")
    def test_qualifier_nao(self):
        b=base();b["claims"][3]["text"]="O indicador mede não fichas virtuais."
        self.refused(b,"AMBIGUOUS_SPAN")
    def test_multi_intent(self):
        b=base();b["claims"][3]["text"]="O indicador mede fichas virtuais e aros sintéticos."
        self.refused(b,"AMBIGUOUS_SPAN")
    def test_vocab_conflict(self):
        v=vocab();v["axes"]["variavel"][1]["aliases"].append("fichas-virtuais")
        self.refused(base(),"VOCAB_CONFLICT",v)
    def test_vocab_qualified_atom_invalid_even_with_pin(self):
        v=vocab();v["axes"]["variavel"][0]["aliases"].append("somente-fichas-virtuais")
        self.refused(base(),"QUALIFIED_OR_MULTI_INTENT",v)
    def test_vocab_stale(self):
        v=vocab();v["revision"]=2;self.refused(base(),"VOCAB_STALE_OR_INACTIVE",v)
    def test_vocab_inactive(self):
        v=vocab();v["state"]="obsolete";self.refused(base(),"VOCAB_STALE_OR_INACTIVE",v)
    def test_vocab_tampered(self):
        v=vocab();v["axes"]["unidade"][0]["aliases"].append("maleta")
        self.refused(base(),"VOCAB_PIN",v,trusted_vocabulary_sha256=sha(raw(VOCAB)))
    def test_data_tampered(self):
        b=base();pin=sha(raw(b));b["records"][0]["value"]=99
        self.refused(b,"BUNDLE_PIN",trusted_bundle_sha256=pin)
    def test_schema_extra_field(self):
        v=vocab();v["answer_map"]={};self.refused(base(),"VOCAB_SCHEMA_FIELDS",v)
    def test_schema_wrong_domain(self):
        self.refused(base(),"VOCAB_DOMAIN",trusted_domain="externo")
    def test_source_unknown_atom(self):
        b=base();b["records"][3]["scope"]["territorio"]="municipio-desconhecido"
        self.refused(b,"SOURCE_UNKNOWN_ATOM")
    def test_source_alias_not_canonical(self):
        b=base();b["records"][3]["scope"]["territorio"]="armazem-azul"
        self.refused(b,"SOURCE_UNKNOWN_ATOM")
    def test_source_unknown_period(self):
        b=base();b["target_scope"]["periodo"]="2111-Q5"
        self.refused(b,"PERIOD_SYNTAX")
    def test_period_generic_not_one_off(self):
        b=base();b["claims"][0]["text"]="O período é o terceiro trimestre de 2098."
        o=invoke(b);self.assertEqual(o["status"],"RULE_BASED_CLOSED_DOMAIN_ONLY")
        self.assertEqual(o["decisoes"][0],"periodo")
    def test_missing_capacity(self):
        b=base();b["records"][2]["active"]=False;self.refused(b,"MISSING_OR_AMBIGUOUS_ACTIVE")
    def test_stale_data(self):
        b=base();b["records"][1]["revision"]=4;self.refused(b,"STALE_ACTIVE")
    def test_conflicting_data(self):
        b=base();b["records"].append(dict(b["records"][0],id="collision"));self.refused(b,"CONFLICT_ACTIVE")
    def test_malformed_vocab_duplicate_json(self):
        vr=b'{"schema":"a","schema":"b"}';br=raw(base())
        o=d.run(br,vr,trusted_bundle_sha256=sha(br),trusted_vocabulary_sha256=sha(vr),
                trusted_domain=DOMAIN,trusted_revision=REVISION)
        self.assertEqual(o["reason"],"DUPLICATE_KEY")
if __name__=="__main__":unittest.main()
