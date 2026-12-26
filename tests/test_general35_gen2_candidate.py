"""Isolated GEN2 candidate checks. No deployment, network target, or live DB.
Existing CI must run the native fixture; local offline is an explicit skip.
"""
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import unittest

REPO=Path(__file__).resolve().parents[1]
CANDIDATE=REPO/"experimentos/general35/gen2_candidate"
MANIFEST="44c907ab7f66383012bcf323e65e6ec4fd0f65d8cb3eb68dbabefff5555c3941"
FILES={
    "scripts/general35_expand_owner.py":"2e886cc9793f24b902aef82148532a88f590ca4ed1cab913cf5cc66066a11dec",
    "scripts/general35_expand_plan.py":"709d99c79ededf0092a4cc2318073b10cc7bd7a8ef9730501eeae1c0eb6749d6",
    "test_general35_expand_owner.py":"4c0f9447a658e5f0100971d0d278f6fa74941074ca3b0e1845f096692d710169",
    "test_general35_expand_owner_native.py":"53c3694808117015c2117245bf0964db75d7c1c8f6ff35b553d3d116a137a448",
}
GENERATED={"core/__init__.py","general_executor/__init__.py","scripts/__init__.py"}
FIXTURES={
    "native_fixture/sql/general35_rotation_audit.sql":"sql/general35_rotation_audit.sql",
    "native_fixture/sql/general35_rotation_guard.sql":"sql/general35_rotation_guard.sql",
    "native_fixture/sql/general35_send_message.sql":"sql/general35_send_message.sql",
    "native_fixture/tests/fixtures/colony35_p0.sql":"tests/fixtures/colony35_p0.sql",
}
RUN="import runpy,sys;sys.path.insert(0,sys.argv[1]);p=sys.argv[2];sys.argv=[p,'-v'];runpy.run_path(p,run_name='__main__')"
def verify(raw,pin):
    if hashlib.sha256(raw).hexdigest()!=pin:raise AssertionError("candidate hash mismatch")
    return raw
def read(base,rel,pin):
    p=base/rel
    if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(base.resolve()):
        raise AssertionError("candidate source path mismatch")
    # No newline normalization: pins bind exact Git content.
    return verify(p.read_bytes(),pin)
def write(root,rel,raw):
    p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
    with p.open("xb") as out:out.write(raw)

def materialize(root):
    manifest=read(CANDIDATE,"DEPENDENCIES.sha256",MANIFEST)
    seen=set()
    for line in manifest.decode("ascii").splitlines():
        pin,rel=line.split("  ",1);p=PurePosixPath(rel)
        if not re.fullmatch("[a-f0-9]{64}",pin) or rel in seen or p.is_absolute() or ".." in p.parts:
            raise AssertionError("invalid dependency manifest")
        seen.add(rel)
        if rel in GENERATED:
            raw=verify(b"\n",pin)
        elif rel=="scripts/general35_expand_plan.py":
            raw=read(CANDIDATE,rel,pin)
        elif rel in FIXTURES:
            raw=read(REPO,FIXTURES[rel],pin)
        else:
            if p.parts[0] not in ("core","general_executor","docs","scripts"):
                raise AssertionError("unexpected dependency scope")
            raw=read(REPO,rel,pin)
        write(root,"dependencies/"+rel,raw)
    if len(seen)!=37 or not (GENERATED|FIXTURES.keys()|{"scripts/general35_expand_plan.py"}).issubset(seen):
        raise AssertionError("incomplete pinned dependencies")
    write(root,"DEPENDENCIES.sha256",manifest)
    for path,pin in FILES.items():
        if path!="scripts/general35_expand_plan.py":
            write(root,path,read(CANDIDATE,path,pin))

class Gen2Candidate(unittest.TestCase):
    def run_candidate(self,*,native):
        ci=os.environ.get("CI","").lower()=="true" or os.environ.get("GITHUB_ACTIONS","").lower()=="true"
        pgbin=os.environ.get("GENERAL35_TEST_PG_BIN")
        if native and not pgbin:
            if ci:self.fail("CI requires isolated PostgreSQL >=16, not a skip")
            self.skipTest("local offline: GENERAL35_TEST_PG_BIN absent; native test not executed")
        with tempfile.TemporaryDirectory(prefix="general35-gen2-ci-") as tmp:
            root=Path(tmp)
            env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","HOME":tmp}
            if native:
                b=Path(pgbin).resolve(strict=True)
                self.assertTrue(all((b/name).is_file() and os.access(b/name,os.X_OK)
                                    for name in ("initdb","pg_ctl","postgres")))
                ver=subprocess.run([str(b/"postgres"),"--version"],env=env,check=True,
                                   text=True,capture_output=True,timeout=5).stdout
                m=re.fullmatch(r"postgres \(PostgreSQL\) ([0-9]+)(?:\.[0-9]+)*(?:[ \t].*)?\n?",ver)
                self.assertTrue(m and int(m[1])>=16,"native PostgreSQL >=16 required")
                env["GENERAL35_TEST_PG_BIN"]=str(b)
            materialize(root)
            script="test_general35_expand_owner_native.py" if native else "test_general35_expand_owner.py"
            result=subprocess.run([sys.executable,"-I","-B","-c",RUN,tmp,str(root/script)],
                                  env=env,cwd=tmp,capture_output=True,text=True,timeout=150)
            report=result.stdout+result.stderr
            self.assertEqual(result.returncode,0,report)
            self.assertNotIn("skipped",report.lower(),report)
            self.assertIn("Ran 2 tests" if native else "Ran 7 tests",report)
            self.assertRegex(report,r"(?m)^OK$")
            print("GEN2_CANDIDATE_NATIVE_2_PASS" if native else "GEN2_CANDIDATE_OFFLINE_7_PASS")
    def test_offline(self):self.run_candidate(native=False)
    def test_native(self):self.run_candidate(native=True)

if __name__=="__main__":unittest.main()
