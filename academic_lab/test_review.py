import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from review import CRITERIA, consolidate


class ReviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        text = 'A pesquisa terá abordagem qualitativa e realizará entrevistas.'
        raw = text.encode()
        (self.root/'source.txt').write_bytes(raw)
        self.manifest = dict(domain='GENERAL',source_domain='GENERAL',document_kind='academic_project',
                             source_path='source.txt',extracted_text_sha256=hashlib.sha256(raw).hexdigest())
        self.review = dict(domain='GENERAL',source_domain='GENERAL',provenance='SESSION_ASSISTANT',
                           reviewer_id='session-1',independent=False,academic_approval=False,
                           extracted_text_sha256=self.manifest['extracted_text_sha256'],
                           findings=[dict(criterion=c,status='REVISION_REQUIRED',
                                          observation='Análise do revisor.',action='Conferir fonte.',
                                          evidence_quote=text) for c in sorted(CRITERIA)])

    def test_forged_quote_is_rejected(self):
        self.review['findings'][0]['evidence_quote']='Este trecho não está no documento de pesquisa.'
        with self.assertRaisesRegex(ValueError,'EVIDENCE_NOT_FOUND'):
            consolidate(self.root,self.manifest,[self.review])

    def test_wrong_document_binding_is_rejected(self):
        self.review['extracted_text_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'SOURCE_MISMATCH'):
            consolidate(self.root,self.manifest,[self.review])

    def test_coordia_review_is_rejected(self):
        self.review['source_domain']='COORDIA'
        with self.assertRaisesRegex(ValueError,'CROSS_DOMAIN'):
            consolidate(self.root,self.manifest,[self.review])

    def test_duplicate_reviewer_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'UNIQUE_REVIEWER'):
            consolidate(self.root,self.manifest,[self.review,copy.deepcopy(self.review)])

    def test_self_asserted_independence_is_rejected(self):
        self.review['independent']=True
        with self.assertRaisesRegex(ValueError,'INDEPENDENCE'):
            consolidate(self.root,self.manifest,[self.review])

    def test_missing_criterion_is_rejected(self):
        self.review['findings'].pop()
        with self.assertRaisesRegex(ValueError,'INCOMPLETE_CRITERIA'):
            consolidate(self.root,self.manifest,[self.review])

    def test_supplied_review_is_not_mislabeled_as_model_execution(self):
        r=consolidate(self.root,self.manifest,[self.review])
        self.assertFalse(r['multi_model_execution'])
        self.assertFalse(r['academic_approval'])
        self.assertFalse(r['l4_homologation'])
        self.assertFalse(r['independent_review'])
        self.assertEqual(r['model_api_calls'],0)
        self.assertEqual(r['semantic_validation'],'NOT_AUTOMATED')


if __name__=='__main__':
    unittest.main()
