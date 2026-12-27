import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from .catalog_candidate import Job, validate_reply
from .queue_candidate import Journal

class CandidateTests(unittest.TestCase):
    def test_unknown(self):
        with self.assertRaises(ValueError):
            Job(str(uuid4()), "a", "b", "shell", 120).reference(100)
    def test_expired(self):
        with self.assertRaises(ValueError):
            Job(str(uuid4()), "a", "b", "windows_status", 100).reference(100)
    def test_wrong_reply(self):
        job = Job(str(uuid4()), "a", "b", "windows_status", 120)
        with self.assertRaises(PermissionError):
            validate_reply({}, job, "a"*64)
    def test_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p = str(Path(d)/"jobs.db")
            job = Job(str(uuid4()), "a", "b", "windows_status", 120)
            ref = job.reference(100)
            self.assertTrue(Journal(p).claim(job.job_id, ref))
            self.assertFalse(Journal(p).claim(job.job_id, ref))
            with self.assertRaises(PermissionError):
                Journal(p).claim(job.job_id, "winbridge-"+"b"*64)
            Journal(p).finish(job.job_id, ref, "a"*64)
            self.assertEqual(Journal(p).status(job.job_id), ("finished", "a"*64))
            self.assertFalse(Journal(p).claim(job.job_id, ref))
