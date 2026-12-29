"""Only offline synthetic inputs; no Windows, credentials, network or SQL."""
import ast
import base64
from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/winbridge01/p2_stage_candidate"
spec=importlib.util.spec_from_file_location("p2_preflight_candidate",BASE/"preflight.py")
pf=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)

class TestConnectionless(unittest.TestCase):
    def test_closed_output_and_no_secret_value_read(self):
        class Guarded(dict):
            def __getitem__(self,key):
                if key in ("GITHUB_TOKEN","GENERAL_LAB_P2_ONCE_PASSWORD"):
                    raise AssertionError("value must not be read")
                return super().__getitem__(key)
        env=Guarded(SYSTEMROOT="C:/Windows",GITHUB_TOKEN="FAKE")
        self.assertNotIn("GITHUB_TOKEN",pf.clean_env(env))
        with self.assertRaises(pf.Refusal):
            pf.clean_env(Guarded(env,GENERAL_LAB_P2_ONCE_PASSWORD="FAKE"))
        self.assertEqual(pf.child_status(0,b"P2_PREFLIGHT_CHILD_MATCH\n",b""),"MATCH")
        self.assertEqual(pf.child_status(1,b"P2_PREFLIGHT_CHILD_STOP DRIVER\r\n",b""),"CHILD_DRIVER")
        for raw in (b"PRIVATE_SECRET",b"P2_PREFLIGHT_CHILD_STOP PRIVATE_SECRET\n",
                    b"P2_PREFLIGHT_CHILD_MATCH\nextra",b"A"*257):
            self.assertEqual(pf.child_status(0,raw,b""),"PARENT_CHILD_UNPROVEN")
        self.assertEqual(pf.child_status(0,b"P2_PREFLIGHT_CHILD_MATCH\n",b"raw"),"PARENT_CHILD_UNPROVEN")

    def test_only_memory_signature_matches_synthetic_key(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
        raw=b"\x01"*32
        pub=Ed25519PrivateKey.from_private_bytes(raw).public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        content=base64.b64encode(raw)+b"\n"
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture"
            path.write_bytes(content)
            pf.sign_probe(path,len(content),{"run":"1"},"fixture",pub)
            with self.assertRaises(pf.Refusal):
                pf.sign_probe(path,len(content),{"run":"1"},"fixture",b"\x02"*32)
            self.assertEqual(path.read_bytes(),content)
            self.assertEqual({p.name for p in Path(tmp).iterdir()},{"fixture"})

    def test_child_no_effect_path_and_parent_scope(self):
        events=[]
        @contextmanager
        def key():
            events.append("hold")
            yield object(),45,lambda:events.append("fence")
            events.append("release")
        with patch.object(pf,"clean_env",return_value={}),patch.object(pf,"bootstrap",return_value=({}, "boot",b"a"*32)),patch.object(pf,"readonly_private_target",key),patch.object(pf,"sign_probe",side_effect=lambda *a:events.append("sign")),patch.object(pf,"driver_probe",side_effect=lambda *a:events.append("driver")):
            self.assertEqual(pf.child({}),(0,"P2_PREFLIGHT_CHILD_MATCH"))
        self.assertEqual(events,["hold","sign","driver","fence","release"])
        @contextmanager
        def signed(mark):
            events.append("client_hold")
            mark("PARENT_DLL_FENCE")
            yield
            mark("PARENT_POST_FENCE")
            events.append("client_release")
        first=types.SimpleNamespace(signed_client=signed,connect_once=MagicMock(side_effect=AssertionError),reserve=MagicMock(side_effect=AssertionError))
        with patch.dict(sys.modules,{"producer_lease_v2":first}),patch.object(pf,"clean_env",return_value={"PATH":"fixture"}),patch.object(pf,"bootstrap",return_value=({}, "boot",b"a"*32)),patch.object(pf.subprocess,"run",return_value=types.SimpleNamespace(returncode=0,stdout=b"P2_PREFLIGHT_CHILD_MATCH\n",stderr=b"")) as launch:
            self.assertEqual(pf.parent({}),(0,"P2_PREFLIGHT_MATCH"))
            self.assertEqual(launch.call_args.args[0][1:4],["-I","-B","-S"])
            self.assertEqual(launch.call_args.args[0][-1],"child")
            self.assertEqual(launch.call_args.kwargs["env"],{"PATH":"fixture"})
            self.assertEqual(launch.call_args.kwargs["timeout"],30)
        first.connect_once.assert_not_called();first.reserve.assert_not_called()
        self.assertEqual(events[-2:],["client_hold","client_release"])

    def test_pinned_template_and_readonly_entrypoint(self):
        text=(BASE/"general26-p2-connectionless-preflight-lab.yml.example").read_text()
        pins=json.loads(text.split("PINS = ",1)[1].splitlines()[0])
        self.assertEqual(len(pins),21)
        for name,stamp in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),stamp)
        self.assertNotIn("secrets.",text)
        self.assertIn("workflow_dispatch:",text)
        self.assertNotIn("pull_request:",text)
        self.assertIn("environment: lab",text)
        self.assertIn("github.run_attempt == '1'",text)
        self.assertEqual((ROOT/".github/workflows/general26-p2-connectionless-preflight-lab.yml").read_bytes(),
                         (BASE/"general26-p2-connectionless-preflight-lab.yml.example").read_bytes())
        ast.parse((BASE/"preflight.py").read_text())
        # Verify direct effect entrypoints are absent in the new proof.
        calls={n.func.attr for n in ast.walk(ast.parse((BASE/"preflight.py").read_text()))
               if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertTrue({"connect","reserve","mkdir","create_directory","write_bytes","write_text",
                         "generate_keypair_to_file","execute","transaction"}.isdisjoint(calls))
        # Actual isolated CLI on non-approved context: fails before native/path operations.
        env={"SYSTEMROOT":"fixture"}
        proc=subprocess.run([sys.executable,"-I","-B","-S",str(BASE/"preflight.py"),"parent"],
                            env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(proc.returncode,1)
        self.assertEqual(proc.stdout.strip(),b"P2_PREFLIGHT_STOP CONTEXT")
        self.assertEqual(proc.stderr,b"")
