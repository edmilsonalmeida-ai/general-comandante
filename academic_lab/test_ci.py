import io
import unittest
from ci import acceptable
from review import render


class ReceiptTests(unittest.TestCase):
    def execute(self, case):
        return unittest.TextTestRunner(stream=io.StringIO()).run(case)

    def test_empty_suite_fails(self):
        self.assertFalse(acceptable(self.execute(unittest.TestSuite())))

    def test_skip_fails(self):
        @unittest.skip('demonstration')
        def skipped():
            pass
        self.assertFalse(acceptable(self.execute(unittest.FunctionTestCase(skipped))))

    def test_failure_fails(self):
        def failure():
            self.fail('negative control')
        self.assertFalse(acceptable(self.execute(unittest.FunctionTestCase(failure))))

    def test_success_passes(self):
        self.assertTrue(acceptable(self.execute(unittest.FunctionTestCase(lambda: None))))

    def test_report_does_not_invent_academic_conclusion_or_source(self):
        result = dict(findings=[], revision_findings=0, source_reference='example',
                      extracted_text_sha256='a'*64)
        report = render(result)
        self.assertNotIn('projeto aproveitável', report)
        self.assertNotIn('FINAL_SUBMISSAO', report)
        self.assertIn('0 achados fornecidos', report)
        self.assertIn('Sem veredito acadêmico automático', report)
