import hashlib
import tempfile
import unittest
from pathlib import Path
from audit import audit, run


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw = b'OBJETIVOS METODOLOGIA CRONOGRAMA'
        (self.root / 'project.txt').write_bytes(self.raw)
        self.manifest = dict(domain='GENERAL', source_domain='GENERAL', document_kind='academic_project',
                             source_path='project.txt', extracted_text_sha256=hashlib.sha256(self.raw).hexdigest())

    def test_cross_domain_is_rejected(self):
        for key in ['domain', 'source_domain']:
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(self.root, dict(self.manifest, **{key: 'COORDIA'}))

    def test_tampered_text_is_rejected(self):
        (self.root / 'project.txt').write_text('changed')
        with self.assertRaisesRegex(ValueError, 'HASH_MISMATCH'):
            audit(self.root, self.manifest)

    def test_traversal_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'OUTSIDE_GENERAL'):
            audit(self.root, dict(self.manifest, source_path='../project.txt'))

    def test_symlink_is_rejected(self):
        (self.root / 'link.txt').symlink_to(self.root / 'project.txt')
        with self.assertRaisesRegex(ValueError, 'SYMLINK'):
            audit(self.root, dict(self.manifest, source_path='link.txt'))

    def test_preflight_never_issues_academic_approval(self):
        result = audit(self.root, self.manifest)
        self.assertEqual(result['academic_verdict'], 'NOT_ISSUED')
        self.assertFalse(result['submission_ready'])
        self.assertFalse(result['l4_homologation'])
        self.assertEqual(result['external_calls'], 0)

    def test_bibliography_line_wrap_does_not_hide_year_conflict(self):
        raw = 'Tetila (1994)\nREFERÊNCIAS\nTETILA, José. Título. Campo\nGrande: Editora, 1993.'.encode()
        (self.root / 'project.txt').write_bytes(raw)
        result = audit(self.root, dict(self.manifest, extracted_text_sha256=hashlib.sha256(raw).hexdigest()))
        self.assertIn('YEAR_CONFLICT_TETILA', [x['code'] for x in result['checks']])

    def test_output_outside_root_is_rejected(self):
        import json
        (self.root / 'manifest.json').write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, 'OUTSIDE_GENERAL'):
            run(self.root, 'manifest.json', '../report.json')

    def test_input_cannot_be_overwritten(self):
        import json
        (self.root / 'manifest.json').write_text(json.dumps(self.manifest))
        with self.assertRaisesRegex(ValueError, 'OVERWRITE'):
            run(self.root, 'manifest.json', 'project.txt')


if __name__ == '__main__':
    unittest.main()
