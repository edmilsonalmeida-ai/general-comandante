"""Offline contract for the owner-gated, read-only inventory. Never launch WSL."""
import json
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest
from unittest.mock import patch

EXAMPLE = (Path(__file__).resolve().parents[1] / 'experimentos/general35'
           / 'd3_transfer_candidate/general35-p2-d3-resources-lab.yml.example')


class ResourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = EXAMPLE.read_text('utf-8')
        cls.source = textwrap.dedent(cls.template.split('run: |\n', 1)[1])
        cls.module = {'__name__': 'inactive_lab_test'}
        exec(compile(cls.source, 'inventory.example', 'exec'), cls.module)

    def test_workflow_matches_reviewed_template(self):
        active = Path(__file__).resolve().parents[1] / '.github/workflows/general35-p2-d3-resources-lab.yml'
        self.assertEqual(active.read_bytes(), EXAMPLE.read_bytes())
        self.assertEqual(self.template.count('run: |'), 1)
        self.assertIn('on:\n  workflow_dispatch:\npermissions: {}', self.template)

    def test_static_admission_and_no_side_effects(self):
        for text in ('permissions: {}', 'environment: lab', 'workflow_dispatch:',
                     "github.ref == 'refs/heads/main'", "github.actor_id == '334182461'",
                     "github.run_attempt == '1'", "github.repository_id == '1389293938'",
                     'cancel-in-progress: false', 'shell: python.exe -I -B -S {0}',
                     'GENERAL-LAB-WINDOWS', "'--distribution', 'Ubuntu-24.04'"):
            self.assertIn(text, self.template)
        for word in ('secrets.', 'uses:', 'checkout@', 'shell=True', 'urllib', 'socket',
                     'requests.', 'pip install', 'apt-get', 'write_text', 'os.system'):
            self.assertNotIn(word, self.template)
        with patch.dict('os.environ', {}, clear=True), patch.object(subprocess, 'run') as run:
            with self.assertRaises(PermissionError):
                self.module['report']()
            run.assert_not_called()

    @unittest.skipUnless(sys.platform.startswith('linux'), 'Linux probe only')
    def test_linux_subprocess_sanitized_read_only(self):
        p = subprocess.run([sys.executable, '-I', '-B', '-S', '-'], cwd='/', env={},
                           input=self.module['PROBE'], capture_output=True, check=True, timeout=10)
        self.assertFalse(p.stderr)
        result = self.module['validate'](p.stdout)
        self.assertEqual(len(result), 10)
        self.assertTrue(all(type(v) in (int, bool) for v in result.values()))

    def test_unknown_keys_duplicate_names_types_and_impossible_values(self):
        validate = self.module['validate']
        good = dict(x86_64=True, avx2=True, cpus=4, load1_milli=10, total_mib=4096,
                    available_mib=128, root_cgroup_mib=-1, disk_free_mib=100,
                    cli_known_path=False, model_known_path=False)
        raw = json.dumps(good).encode()
        self.assertEqual(validate(raw), good)
        invalid = [b'{"cpus": 1, '+raw[1:], b'x'*1024, b'{}', b'[]', b'bad']
        invalid += [json.dumps(dict(good, **{k: v})).encode() for k, v in (
            ('hostname', 'test'), ('cpus', 0), ('cpus', True), ('avx2', 1),
            ('available_mib', 4097), ('root_cgroup_mib', -2), ('disk_free_mib', '1'))]
        for data in invalid:
            with self.assertRaises(ValueError):
                validate(data)
