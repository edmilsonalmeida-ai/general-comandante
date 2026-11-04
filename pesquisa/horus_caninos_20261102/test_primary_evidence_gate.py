"""Micélio G0 | testes adversariais de contestação de artigos originais."""
import importlib.util
import json
from pathlib import Path
import unittest

PATH=Path(__file__).with_name("primary_evidence_gate.py")
SPEC=importlib.util.spec_from_file_location("horus_primary_gate", PATH)
g=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g)
DOI="10.1016/j.ydbio.2009.07.015"

def jats(doi=DOI,methods=True,results=True):
    body='<sec><title>Materials and Methods</title><p>Conditional mouse knockout with relevant controls.</p></sec>' if methods else ''
    body+= '<sec><title>Results</title><p>Arrest of development was observed in mice.</p></sec>' if results else ''
    return ('<article><front><article-meta><article-id pub-id-type="doi">'+doi+
            '</article-id></article-meta></front><body>'+body+'</body></article>').encode()

class FakeResponse:
    def __init__(self,raw):self.raw=raw
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def read(self,n):return self.raw[:n]

def opener(raw):
    return lambda url,timeout:FakeResponse(raw)

class EvidenceGateTests(unittest.TestCase):
    def test_real_doi_and_fulltext_sections(self):
        x=g.fetch_primary(DOI,opener(jats()))
        self.assertEqual(x["source_access"],"METHODS_AND_RESULTS_RETRIEVED")
        self.assertEqual(x["retrieval"],"FULL_TEXT_JATS_RETRIEVED")
        self.assertTrue(x["methods_excerpt"] and x["results_excerpt"])
        self.assertFalse(x["is_independent_methodological_audit"])
    def test_mismatched_doi_not_verified(self):
        x=g.fetch_primary(DOI,opener(jats("10.1/wrong")))
        self.assertEqual(x["source_access"],"NOT_VERIFIED")
    def test_unapproved_doi_rejected(self):
        with self.assertRaisesRegex(ValueError,"DOI_NOT_ALLOWLISTED"):
            g.fetch_primary("10.9999/fake",opener(jats()))
    def test_fulltext_without_methods_is_insufficient(self):
        x=g.fetch_primary(DOI,opener(jats(methods=False)))
        self.assertEqual(x["source_access"],"FULL_TEXT_SECTIONS_INCOMPLETE")
    def test_fetch_failure_is_pending(self):
        def broken(url,timeout):raise OSError("offline")
        x=g.fetch_primary(DOI,broken)
        self.assertEqual(x["source_access"],"NOT_VERIFIED")
    def test_no_fabricated_source_allowed(self):
        with self.assertRaisesRegex(ValueError,"UNSAFE_DOI"):
            g.build_packet([DOI,DOI],opener(jats()))
    def test_pack_counts_fulltext_not_homologation(self):
        x=g.build_packet([DOI],opener(jats()))
        self.assertEqual(x["verified_fulltext_count"],1)
        self.assertFalse(x["scientific_homologation"])
    def test_denial_without_original_is_pending(self):
        d={"doi":DOI,"kind":"DENIAL_OF_PUBLISHED_RESULT"}
        self.assertEqual(g.evaluate_dispute(d,{"sources":[]}),
                         "PENDENTE_VERIFICACAO_PRIMARIA")
    def test_summary_only_is_pending(self):
        d={"doi":DOI,"kind":"DENIAL_OF_PUBLISHED_RESULT","method_assessment":"no samples checked",
           "result_assessment":"no numerical analysis","limitation_assessment":"no limitations checked",
           "counter_evidence_doi":[]}
        p={"sources":[{"doi":DOI,"source_access":"NOT_VERIFIED"}]}
        self.assertEqual(g.evaluate_dispute(d,p),"PENDENTE_VERIFICACAO_PRIMARIA")
    def test_reviewed_study_is_not_automatically_refuted(self):
        d={"doi":DOI,"kind":"DENIAL_OF_PUBLISHED_RESULT",
           "method_assessment":"Methodological criticism of study design",
           "result_assessment":"Reanalysis of published results needed",
           "limitation_assessment":"Effect could be model-dependent",
           "counter_evidence_doi":["10.10/other"]}
        p={"sources":[{"doi":DOI,"source_access":"METHODS_AND_RESULTS_RETRIEVED"}]}
        self.assertEqual(g.evaluate_dispute(d,p),
                         "CONTESTACAO_DOCUMENTADA_AGUARDA_VALIDACAO_INDEPENDENTE")
    def test_interpretation_different_from_published_result(self):
        d={"doi":DOI,"kind":"UNSUPPORTED_EXTRAPOLATION"}
        self.assertEqual(g.evaluate_dispute(d,{"sources":[]}),
                         "CRITICA_DE_EXTRAPOLACAO_NAO_REFUTA_O_ARTIGO")
    def test_refuse_without_study_cannot_invalidate_paper(self):
        x=g.annotate_agent_review({"status":"REFUSE","objections":["no evidence"],
                                   "paper_disputes":[]},{"sources":[]})
        self.assertFalse(x["independent_scientific_validation"])
        self.assertEqual(x["refusal_meaning"],
                         "RECUSA_DE_ACEITAR_INFERENCIA_NAO_REFUTACAO_DE_ARTIGO")
    def test_no_cross_project_in_manifest(self):
        packet=g.build_packet([DOI],opener(jats()))
        self.assertEqual(packet["repo_isolation"],"GENERAL_HORUS_ONLY")
        self.assertNotIn("patient",json.dumps(packet).lower())

if __name__=="__main__":unittest.main(verbosity=2)
