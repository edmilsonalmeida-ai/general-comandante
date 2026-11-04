"""Offline adversarial tests for HÓRUS G7 — no model credits or live viral experiments."""
import importlib.util
import json
import os
from pathlib import Path
from unittest import TestCase, main, mock

P = Path(__file__).with_name("hypothesis_crossspecies_g7.py")
spec=importlib.util.spec_from_file_location("horus_g7",P)
g=importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
class Response:
    def __init__(self, b): self.b=b
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self,limit): return self.b[:limit]
def article(doi,method=True,result=True):
    sections=("<sec><title>Materials and Methods</title><p>"
              "We analyzed controlled publicly reported study data.</p></sec>" if method else "")
    sections+=("<sec><title>Results</title><p>"
               "The study described its findings with reported observations.</p></sec>"
               if result else "")
    return (f'<article><front><article-meta><article-id pub-id-type="doi">{doi}'
            f'</article-id></article-meta></front><body>{sections}</body></article>').encode()
def all_sources(url,timeout):
    pmc=url.split("/")[-2]
    matches=[x for x in g.SOURCES if x[1]==pmc]
    if not matches: raise OSError("unknown PMCID")
    return Response(article(matches[0][0]))
class FakeDeepSeek:
    def __init__(self): self.calls=[]
    def __call__(self,request,timeout):
        body=json.loads(request.data)
        self.calls.append(body)
        assert "dados_brutos" not in json.dumps(body).lower()
        v={"verdict":"ANALOGIA_APENAS","evidence":["The study reports selection"],
           "counterevidence":["No identified shared dental mutation"],
           "falsifiable_predictions":["Compare public host gene networks"],
           "missing_data":["Direct historical canine genotype"],
           "source_do_is":["10.1073/pnas.2116630118"]}
        return Response(json.dumps({"model":"mock-no-charge",
                "choices":[{"message":{"content":json.dumps(v)}}],
                "usage":{"total_tokens":100+i}}).encode())
class EvidenceTests(TestCase):
    def test_six_distinct_primary_dois(self):
        self.assertEqual(len(set(x[0] for x in g.SOURCES)),6)
    def test_primary_schema(self):
        p=g.packet(all_sources)
        self.assertTrue(p["ready_for_paid"])
        self.assertEqual(p["valid_count"],6)
        self.assertEqual(p["domain"],"GENERAL_HORUS_ONLY")
    def test_original_doi_and_sha(self):
        x=g.source(all_sources,*g.SOURCES[0])
        self.assertEqual(x["access"],"METHODS_RESULTS_READABLE")
        self.assertEqual(len(x["sha256_original_xml"]),64)
    def test_wrong_doi_blocks(self):
        x=g.source(lambda url,timeout: Response(article("10.9999/wrong")),*g.SOURCES[0])
        self.assertEqual(x["access"],"PENDENTE_VERIFICACAO_PRIMARIA")
        self.assertTrue(x["mismatch"])
    def test_no_methods_blocks(self):
        x=g.source(lambda url,timeout: Response(article(g.SOURCES[0][0],False)),*g.SOURCES[0])
        self.assertEqual(x["access"],"PENDENTE_VERIFICACAO_PRIMARIA")
    def test_no_results_blocks(self):
        x=g.source(lambda url,timeout: Response(article(g.SOURCES[0][0],True,False)),*g.SOURCES[0])
        self.assertEqual(x["access"],"PENDENTE_VERIFICACAO_PRIMARIA")
    def test_no_network_blocks(self):
        def fail(url,timeout): raise OSError("offline")
        p=g.packet(fail)
        self.assertFalse(p["ready_for_paid"])
        self.assertEqual(p["valid_count"],0)
    def test_no_research_without_fossil_and_regulatory_evidence(self):
        p=g.packet(all_sources)
        p["sources"][0]["access"]="PENDENTE_VERIFICACAO_PRIMARIA"
        p["ready_for_paid"]=False
        with self.assertRaisesRegex(ValueError,"PRIMARY_ACCESS"):
            g.run_review(p)
    def test_data_leak_blocked(self):
        with self.assertRaisesRegex(ValueError,"NO_GO_INPUT"):
            g.safe_json({"paciente:":"name"})
    def test_project_boundary_blocked(self):
        with self.assertRaisesRegex(ValueError,"NO_GO_INPUT"):
            g.safe_json({"project":"coordia"})
    def test_budget_lower_than_20_cents(self):
        p=g.packet(all_sources)
        x=g.messages(p)
        self.assertLess(2*g.estimated_reserve(g.safe_json(x)),g.BUDGET_USD)
    def test_no_secret_without_authorization(self):
        with self.assertRaisesRegex(ValueError,"NO_GO_AUTH"):
            g.run_review(g.packet(all_sources))
    def test_model_schema_requires_sources(self):
        with self.assertRaisesRegex(ValueError,"NO_GO_SCHEMA"):
            g.check_review({"verdict":"ANALOGIA_APENAS"})
    def test_reviewer_b_sees_a(self):
        p=g.packet(all_sources)
        x=g.messages(p,{"verdict":"ANALOGIA_APENAS"})
        self.assertIn("other_agent_review",json.loads(x["messages"][1]["content"]))
    def test_no_lab_instructions_in_question(self):
        self.assertIn("Nao sugerir intervencoes",g.QUESTION)
    def test_missing_supplements_declared(self):
        p=g.packet(all_sources)
        self.assertFalse(any(x["supplements_checked"] for x in p["sources"]))
    def test_model_only_two_requests(self):
        p=g.packet(all_sources)
        class Reviewer:
            def __init__(self): self.calls=[]
            def __call__(self,request,timeout):
                self.calls.append(json.loads(request.data))
                v={"verdict":"ANALOGIA_APENAS","evidence":["study supports limited mechanism"],
                   "counterevidence":["no shared variant demonstrated"],
                   "falsifiable_predictions":["compare archival public gene annotations"],
                   "missing_data":["ancestral canine causal DNA"],
                   "source_do_is":[g.SOURCES[0][0]]}
                return Response(json.dumps({"model":"mock-no-charge",
                     "choices":[{"message":{"content":json.dumps(v)}}],
                     "usage":{"total_tokens":99}}).encode())
        client=Reviewer()
        with mock.patch.dict(os.environ, {"HORUS_G7_AUTH":g.AUTH,
                 "GITHUB_REPOSITORY":g.REPO,
                 "DEEPSEEK_PRICE_REVALIDATED":"2026-11-02",
                 "GENERAL_DEEPSEEK_API_KEY":"synthetic-test-key"}):
            result=g.run_review(p,request=client)
        self.assertEqual(len(client.calls),2)
        self.assertEqual(result["model_calls"],2)
        self.assertFalse(result["scientific_homologation"])
        self.assertEqual(result["claim_of_identical_causal_mutation"],"NOT_DEMONSTRATED")
        self.assertIn("other_agent_review",json.loads(client.calls[1]["messages"][1]["content"]))
    def test_model_cannot_autohomologate_causality(self):
        p=g.packet(all_sources)
        class Mistaken:
            def __call__(self,request,timeout):
                v={"verdict":"IDENTIDADE_DEMONSTRADA","evidence":["unverified"],
                   "counterevidence":[],"falsifiable_predictions":[],"missing_data":[],
                   "source_do_is":[]}
                return Response(json.dumps({"model":"mock","choices":[{"message":{
                       "content":json.dumps(v)}}],"usage":{"total_tokens":12}}).encode())
        with mock.patch.dict(os.environ, {"HORUS_G7_AUTH":g.AUTH,
                 "GITHUB_REPOSITORY":g.REPO,
                 "DEEPSEEK_PRICE_REVALIDATED":"2026-11-02",
                 "GENERAL_DEEPSEEK_API_KEY":"synthetic-test-key"}):
            r=g.run_review(p,request=Mistaken())
        self.assertTrue(all(x["review"]["verdict"]=="NAO_VERIFICADO" for x in r["reviews"]))
    def test_ancient_dental_gene_not_claimed(self):
        self.assertIn("Nao afirme um gene/mutacao de canino ancestral",g.QUESTION)
if __name__=="__main__":main(verbosity=2)
