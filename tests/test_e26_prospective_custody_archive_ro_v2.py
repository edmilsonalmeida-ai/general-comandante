"""Offline proof of git archive's real DOS regular member encoding and fail-closed contours."""
import ast,hashlib,io,pathlib,re,stat,subprocess,textwrap,unittest,warnings,zipfile

ROOT=pathlib.Path(__file__).resolve().parents[1]
T=ROOT/"experimentos/general26/prospective_hold_candidate/reconcile-ro-v2.yml.example"
ACTIVE=ROOT/".github/workflows/general26-prospective-policy-reconcile-ro-v2-lab.yml"
class ArchiveRO(unittest.TestCase):
    def setUp(self):
        text=T.read_text()
        tree=ast.parse(textwrap.dedent(text.split("        run: |\n",1)[1]))
        keep={"FILES","FILE_PINS","PACKAGE_PIN"}
        defs={"need","regular_member","checked_sources"}
        nodes=[n for n in tree.body if (isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in keep)
               or (isinstance(n,ast.FunctionDef) and n.name in defs)]
        self.ns=dict(hashlib=hashlib,io=io,re=re,stat=stat,zipfile=zipfile)
        exec(compile(ast.Module(body=nodes,type_ignores=[]),"<offline archive contour>","exec"),self.ns)
        self.paths=self.ns["FILES"]
        self.fixture_sha="a"*40
    def test_exact_active_and_unchanged_after_parser(self):
        self.assertTrue(ACTIVE.is_file())
        self.assertEqual(ACTIVE.read_bytes(),T.read_bytes())
        old=(T.parent/"reconcile-ro.yml.example").read_text()
        new=T.read_text()
        self.assertEqual(old.split("          def clean_environment",1)[1].replace(
            'stage="WRAPPER_SOURCE_PINS"\n              sources=checked_sources(raw,sha)','sources=checked_sources(raw,sha)'),
            new.split("          def clean_environment",1)[1])
        for name in ("FILES","FILE_PINS","PACKAGE_PIN"):
            old_line=next(l for l in old.splitlines() if l.startswith("          "+name+"="))
            self.assertIn(old_line,new)
    def test_real_git_archive_exact_six_paths(self):
        sha=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,timeout=10).decode().strip()
        raw=subprocess.check_output(["git","archive","--format=zip","--prefix=general-comandante-"+sha+"/",
            "HEAD","--",*self.paths],cwd=ROOT,timeout=30)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos=[z.getinfo("general-comandante-"+sha+"/"+p) for p in self.paths]
            self.assertTrue(any(i.create_system==0 and i.external_attr==0 for i in infos))
            self.assertTrue(any(not stat.S_ISREG(i.external_attr>>16) for i in infos))
            self.assertTrue(all(self.ns["regular_member"](i) for i in infos))
        self.assertEqual(self.ns["checked_sources"](raw,sha),[(ROOT/p).read_bytes() for p in self.paths])
    def archive(self,kind):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            for n,p in enumerate(self.paths):
                name="general-comandante-"+self.fixture_sha+"/"+p
                info=zipfile.ZipInfo(name);info.create_system=3;info.external_attr=0o100644<<16
                data=(ROOT/p).read_bytes()
                if n==0:
                    if kind=="missing":continue
                    if kind=="path":info.filename="other/"+p
                    if kind=="symlink":info.external_attr=0o120777<<16
                    if kind=="dos_dir":info.create_system=0;info.external_attr=16
                    if kind=="dos_unexpected":info.create_system=0;info.external_attr=32
                    if kind=="unix_notype":info.external_attr=0o644<<16
                    if kind=="dir":info.external_attr=0o40755<<16
                    if kind=="large_member":data=b"x"*131072
                    if kind=="tamper":data+=b"# changed"
                z.writestr(info,data)
                if n==0 and kind=="duplicate":
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore",UserWarning)
                        z.writestr(info,data)
            if kind=="count":
                for k in range(3994):z.writestr("unselected/"+str(k),b"")
        return buf.getvalue()
    def test_unix_regular_and_negative_stages(self):
        parse=self.ns["checked_sources"];sha=self.fixture_sha
        self.assertEqual(parse(self.archive("normal"),sha),[(ROOT/p).read_bytes() for p in self.paths])
        for kind,stage in (
            ("missing","PATH"),("path","PATH"),("duplicate","PATH"),("symlink","FORMAT"),
            ("dos_dir","FORMAT"),("dos_unexpected","FORMAT"),("unix_notype","FORMAT"),
            ("dir","FORMAT"),("large_member","SIZE"),("tamper","HASH"),("count","COUNT")):
            with self.subTest(kind=kind),self.assertRaises(PermissionError):
                parse(self.archive(kind),sha)
            self.assertEqual(self.ns["stage"],"WRAPPER_SOURCE_"+stage)
        with self.assertRaises(zipfile.BadZipFile):parse(b"not a zip",sha)
        self.assertEqual(self.ns["stage"],"WRAPPER_SOURCE_FORMAT")
        with self.assertRaises(PermissionError):parse(b"x"*8388609,sha)
        self.assertEqual(self.ns["stage"],"WRAPPER_SOURCE_SIZE")
if __name__=="__main__":unittest.main()
