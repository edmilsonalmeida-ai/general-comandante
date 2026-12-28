import tempfile, unittest, subprocess, sys, json
from pathlib import Path
from unittest.mock import patch
import diagnostic as d
class Tests(unittest.TestCase):
    def test_classification(self):
        vals=[([], "ABSENT", False, d.MISSING),([], "ABSENT", True,"ORPHAN_OR_UNPROVEN"),
              ([], "FOREIGN", False,"ORPHAN_OR_UNPROVEN"),(["3.3.11","3.3.11"], "MATCH", True,"DUPLICATE_METADATA"),
              (["3.3.10"], "MATCH",True,"VERSION_MISMATCH"),(["3.3.11"], "FOREIGN",True,"METADATA_SPEC_INCONSISTENT"),
              (["3.3.11"], "MATCH",True,d.MATCH),([], "UNKNOWN",False,"ORPHAN_OR_UNPROVEN")]
        for versions,spec,remnant,expected in vals:
            with self.subTest(expected=expected):self.assertEqual(d.classify(versions,spec,remnant,"3.3.11"),expected)
    def test_known_scope_results(self):
        with patch.object(d,"scope",return_value=Path("/synthetic")),patch.object(d.os,"environ",{}):
            for cat,wanted in [(d.MISSING,"MISSING_ONLY_NEEDS_REVIEW"),("VERSION_MISMATCH","INCONSISTENT_STOP_NO_REPAIR"),(d.MATCH,"DRIVER_IMPORT_AND_LIBPQ_MATCH")]:
                rows={k:d.MATCH for k in d.PINS};rows["psycopg"]=cat
                records={k:"RECORD_HASHED_ENTRIES_MATCH_ONLY" if v==d.MATCH else "RECORD_NOT_CHECKED" for k,v in rows.items()}
                with patch.object(d,"collect",return_value=(rows,records)),patch.object(d,"importcheck",return_value=wanted) as imp:
                    self.assertEqual(d.run(),d.result(wanted,rows,records))
                    self.assertEqual(imp.call_count,int(cat==d.MATCH))
    def test_no_ambient(self):
        with patch.object(d.os,"environ",{"PGPASSWORD":"private"}),patch.object(d,"scope") as scope:
            self.assertEqual(d.run(),d.result("AMBIENT_CONTEXT_REFUSED"));scope.assert_not_called()
    def test_actual_fixed_spec(self):
        with tempfile.TemporaryDirectory() as t:
            site=Path(t)
            self.assertEqual(d.specstate(site,"psycopg"),"ABSENT")
            (site/"psycopg").mkdir();(site/"psycopg"/"__init__.py").write_text("raise RuntimeError('must not import')")
            self.assertEqual(d.specstate(site,"psycopg"),"MATCH")
            self.assertEqual(d.collect(site)[0]["psycopg"],"ORPHAN_OR_UNPROVEN")
    def test_record_integrity(self):
        import hashlib,base64
        with tempfile.TemporaryDirectory() as t:
            site=Path(t);mod=site/"psycopg";mod.mkdir();di=site/"psycopg-3.3.11.dist-info";di.mkdir()
            (mod/"__init__.py").write_text("fixture")
            (di/"METADATA").write_text("Name: psycopg\nVersion: 3.3.11\n")
            def row(path):
                b=(site/path).read_bytes();h=base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode()
                return f"{path},sha256={h},{len(b)}"
            a=row("psycopg/__init__.py");b=row("psycopg-3.3.11.dist-info/METADATA");c="psycopg-3.3.11.dist-info/RECORD,,"
            record=di/"RECORD"
            good="\n".join((a,b,c))+"\n"
            for text,expected in [(good,"RECORD_HASHED_ENTRIES_MATCH_ONLY"),(good+"../private,,\n","RECORD_UNPROVEN"),(good+a+"\n","RECORD_UNPROVEN"),(good+"psycopg/unhashed.py,,\n","RECORD_UNPROVEN"),(good+"psycopg/__pycache__/generated.pyc,,\n","RECORD_HASHED_ENTRIES_MATCH_GENERATED_UNHASHED")]:
                record.write_text(text)
                self.assertEqual(d.verify_record(site,"psycopg","psycopg","3.3.11"),expected)
            record.write_text(good);(mod/"__init__.py").write_text("altered")
            self.assertEqual(d.verify_record(site,"psycopg","psycopg","3.3.11"),"RECORD_UNPROVEN")
    def test_linux_entrypoint(self):
        if sys.platform=="win32":self.skipTest("non-host refusal only")
        p=subprocess.run([sys.executable,"-I","-B",str(Path(d.__file__))],capture_output=True,timeout=10,env={})
        self.assertEqual(p.returncode,1);self.assertEqual(json.loads(p.stdout),d.result());self.assertEqual(p.stderr,b"")
if __name__=="__main__":unittest.main()
