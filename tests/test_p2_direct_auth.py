"""Offline direct-auth wrapper/contour; no live driver, network or credentials."""
import ast
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import textwrap
import types
import unittest
from unittest.mock import patch,MagicMock

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/winbridge01/p2_direct_auth_candidate"
spec=importlib.util.spec_from_file_location("direct_auth_fixture",BASE/"direct_auth.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class DirectAuthTests(unittest.TestCase):
    def test_reuses_exact_auth_and_no_direct_sql_entry(self):
        a=m.load_auth(ROOT)
        self.assertEqual(a.ROLE,"general_lab_p2_once")
        self.assertEqual(a.HOST_PIN,"4ab4a64906db1c640582e0beb77d6f1f2d8681c6992fb746d9a1b6af36bf8e69")
        self.assertEqual(hashlib.sha256((ROOT/m.AUTH_SOURCE).read_bytes()).hexdigest(),m.AUTH_SHA256)
        self.assertEqual(a.classify_message("ERROR:  password authentication failed for user 'general_lab_p2_once'","fixture.invalid","SYNTHETIC_SECRET"),"PROXY_PASSWORD_AUTH_REFUSED")
        tree=ast.parse((BASE/"direct_auth.py").read_text())
        calls={x.func.attr for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute)}
        self.assertTrue({"connect","execute","reserve","transaction","write_bytes","write_text"}.isdisjoint(calls))
        base=Path("/opt/hostedtoolcache/Python/3.11.14/x64")
        self.assertTrue(m.loader_env_ok({},base))
        self.assertTrue(m.loader_env_ok({"LD_LIBRARY_PATH":str(base/"lib")},base))
        self.assertFalse(m.loader_env_ok({"LD_LIBRARY_PATH":str(base/"lib")+":/tmp"},base))
        self.assertFalse(m.loader_env_ok({"LD_PRELOAD":"fixture"},base))

    def test_synthetic_connection_boundary_and_closed_output(self):
        a=m.load_auth(ROOT)
        env={"GENERAL_LAB_PGHOST":"fixture.invalid","GENERAL_LAB_P2_ONCE_PASSWORD":"SYNTHETIC_SECRET"}
        def credentials(values):
            return values.pop("GENERAL_LAB_PGHOST"),values.pop("GENERAL_LAB_P2_ONCE_PASSWORD")
        def connection(pg,host,secret,mark):
            for phase in ("CONNECT_BEGIN","CONNECT_RETURNED","CONTEXT_VERIFIED","CLOSED"): mark(phase)
        with patch.object(m,"context",return_value=(ROOT,BASE)),patch.object(m,"load_auth",return_value=a),patch.object(a,"credentials",side_effect=credentials),patch.object(m,"verified_driver",return_value=(object(),160011)),patch.object(a,"connect_and_close",side_effect=connection) as call:
            code,out=m.run(env)
            self.assertEqual(code,0)
            self.assertEqual(out,"P2_DIRECT_AUTH_MATCH libpq_version=160011 connection_api_calls=1 tls_context_verified=true closed=true application_sql=0 permit_calls=0")
            call.assert_called_once()
        self.assertEqual(env,{})
        env={"GENERAL_LAB_PGHOST":"fixture.invalid","GENERAL_LAB_P2_ONCE_PASSWORD":"SYNTHETIC_SECRET"}
        def fail(pg,host,secret,mark):
            mark("CONNECT_BEGIN")
            raise RuntimeError(secret)
        with patch.object(m,"context",return_value=(ROOT,BASE)),patch.object(m,"load_auth",return_value=a),patch.object(a,"credentials",side_effect=credentials),patch.object(m,"verified_driver",return_value=(object(),160011)),patch.object(a,"connect_and_close",side_effect=fail) as call:
            code,out=m.run(env)
            self.assertEqual(code,1);self.assertEqual(out,"P2_DIRECT_AUTH_STOP CONNECT_BEGIN SQLSTATE=UNKNOWN CATEGORY=UNKNOWN ERROR_SHAPE=NON_PG SQLSTATE_SHAPE=UNAVAILABLE")
            call.assert_called_once()
        self.assertEqual(env,{})

    def test_secret_shape_refuses_before_driver_without_leak(self):
        a=m.load_auth(ROOT)
        for secret,expected in (
            ("SYNTHETIC_SECRET","OK"),("SYNTHETIC SECRET","OK"),
            (" SYNTHETIC_SECRET","SECRET_EDGE_WS"),("SYNTHETIC_SECRET ","SECRET_EDGE_WS"),
            ("\tSYNTHETIC_SECRET","SECRET_EDGE_WS"),("SYNTHETIC_SECRET\t","SECRET_EDGE_WS"),
            ("SYNTHETIC_SECRET\r","SECRET_LINEBREAK"),("SYNTHETIC\nSECRET","SECRET_LINEBREAK"),
            ("\r\nSYNTHETIC_SECRET","SECRET_LINEBREAK"),
        ):
            with self.subTest(expected=expected):
                self.assertEqual(m.secret_shape(secret),expected)
                env={"GENERAL_LAB_PGHOST":"fixture.invalid","GENERAL_LAB_P2_ONCE_PASSWORD":secret}
                def credentials(values):
                    return values.pop("GENERAL_LAB_PGHOST"),values.pop("GENERAL_LAB_P2_ONCE_PASSWORD")
                def connection(pg,host,value,mark):
                    self.assertEqual(value,secret)
                    for phase in ("CONNECT_BEGIN","CONNECT_RETURNED","CONTEXT_VERIFIED","CLOSED"):
                        mark(phase)
                with patch.object(m,"context",return_value=(ROOT,BASE)),patch.object(m,"load_auth",return_value=a),patch.object(a,"credentials",side_effect=credentials),patch.object(m,"verified_driver",return_value=(object(),160011)) as driver,patch.object(a,"connect_and_close",side_effect=connection) as call:
                    code,out=m.run(env)
                    if expected=="OK":
                        self.assertEqual(code,0)
                        call.assert_called_once()
                        driver.assert_called_once()
                    else:
                        self.assertEqual(code,1)
                        self.assertEqual(out,"P2_DIRECT_AUTH_STOP DESTINATION SECRET_SHAPE="+expected)
                        call.assert_not_called()
                        driver.assert_not_called()
                    self.assertNotIn("SYNTHETIC",out)
                self.assertEqual(env,{})
        self.assertEqual(m.secret_shape(""),"SECRET_INVALID")

    def test_driver_map_diagnostic_stages_and_no_connection(self):
        self.assertTrue(m.supported_libpq(190000))
        self.assertFalse(m.supported_libpq(190001))
        self.assertFalse(m.supported_libpq(200000))
        self.assertFalse(m.supported_libpq(True))
        self.assertFalse(m.supported_libpq(159999))
        seen=[]
        def observe(stage,value=None):
            seen.append((stage,value))
        with patch.object(Path,"read_text",return_value=""):
            with self.assertRaises(m.Refusal):
                m.actual_libpq(observe)
        self.assertEqual(seen,[("MAP_SHAPE",None)])
        seen.clear()
        with patch.object(Path,"read_text",return_value="000-001 r--p 0 00:00 1 /tmp/libpq.so.5\n"):
            with self.assertRaises(m.Refusal):
                m.actual_libpq(observe)
        self.assertEqual(seen,[("MAP_SHAPE",None),("MAP_PATH",None)])
        fixture=(BASE/"driver_preflight.py").read_text()
        tree=ast.parse(fixture)
        calls={x.func.attr for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute)}
        self.assertTrue({"connect_and_close","credentials","execute","reserve"}.isdisjoint(calls))
        self.assertIn('patch.object(pg.Connection,"_connect_attempt"',fixture)
        self.assertIn('patch.object(pc,"conninfo_attempts"',fixture)
        self.assertIn(hashlib.sha256((BASE/"direct_auth.py").read_bytes()).hexdigest(),fixture)
        ci=(ROOT/".github/workflows/general26-p2-driver-preflight-ci.yml").read_text()
        self.assertIn(hashlib.sha256((BASE/"driver_preflight.py").read_bytes()).hexdigest(),ci)
        self.assertIn("runs-on: ubuntu-24.04",ci)
        self.assertIn("pull_request:",ci)
        self.assertNotIn("secrets.",ci)
        self.assertNotIn("environment: lab",ci)

    def test_exact_multiline_aggregate_grammar(self):
        a=m.load_auth(ROOT)
        host="fixture.invalid";secret="SYNTHETIC_SECRET"
        r="ERROR:  password authentication failed for user 'general_lab_p2_once'"
        t="channel binding required, but SSL not in use"
        def block(addr,reason):
            return 'connection failed: connection to server at "'+host+'" ('+addr+'), port 5432 failed: '+reason
        def agg(entries):
            return entries[-1][1]+"\n"+m.AGG_HEADER+"\n"+"\n".join(
                "- host: "+repr(host)+", port: 5432, hostaddr: "+repr(addr)+": "+message
                for addr,message in entries)
        v4,v6="192.0.2.1","2001:db8::2"
        base=[(v4,block(v4,r)),(v6,block(v6,r))]
        valid=agg(base)
        cases=[
            (valid,("PROXY_PASSWORD_AUTH_REFUSED",2)),
            (agg([(v4,block(v4,r)),(v6,block(v6,t))]),("MIXED",2)),
            (agg([(v4,block(v4,t)),(v6,block(v6,t))]),("CHANNEL_BINDING",2)),
            (agg([(v4,block(v4,"Connection refused\n"+m.TCP_HINT)),(v6,block(v6,"Connection refused\n"+m.TCP_HINT))]),("TCP_REFUSED",2)),
            (agg([(v4,block(v4,"SSL error: certificate verify failed: unable to get local issuer certificate")),(v6,block(v6,"SSL error: certificate verify failed: unable to get local issuer certificate"))]),("TLS_CA",2)),
            (agg([(v4,block(v4,"ERROR:  unsupported startup parameter in options: default_transaction_read_only")),(v6,block(v6,"ERROR:  unsupported startup parameter in options: default_transaction_read_only"))]),("STARTUP_OPTION_REFUSED",2)),
            (agg([(v4,block(v4,r)),(v6,block(v6,"unrecognized"))]),("UNKNOWN",2)),
            (valid.replace("port: 5432","port: '5432'"),("UNKNOWN",None)),
            (valid.replace("host: 'fixture.invalid'","host: 'wrong.invalid'",1),("UNKNOWN",None)),
            (valid.replace("hostaddr: '192.0.2.1'","hostaddr: 'bad'"),("UNKNOWN",None)),
            ("wrong "+valid,("UNKNOWN",None)),
            (valid+"\n"+secret,("UNKNOWN",None)),
            (agg(base*5),("UNKNOWN",None)),
            (agg(base[:1]),("UNKNOWN",None)),
            (agg([(v4,block(v6,r)),(v6,block(v6,r))]),("UNKNOWN",2)),
            (valid.replace("general_lab_p2_once","different_role"),("UNKNOWN",2)),
            (valid.replace("\n","\r\n"),("PROXY_PASSWORD_AUTH_REFUSED",2)),
        ]
        for value,expected in cases:
            with self.subTest(category=expected[0]):
                self.assertEqual(m.aggregate_reason(value,a,host,secret),expected)
                marker=m.stop_marker("CONNECT_BEGIN","UNKNOWN",expected[0],"MULTILINE","ABSENT",a,expected[1])
                self.assertNotIn(host,marker);self.assertNotIn(secret,marker)
                self.assertNotIn(v4,marker);self.assertNotIn(v6,marker)
        role_limit='FATAL:  too many connections for role "general_lab_p2_once"'
        global_limit="FATAL:  sorry, too many clients already"
        reserved="FATAL:  remaining connection slots are reserved for roles with the SUPERUSER attribute"
        for first,second,expected in (
            (role_limit,role_limit,"ROLE_CONNECTION_LIMIT"),
            (global_limit,global_limit,"GLOBAL_CONNECTION_LIMIT"),
            (reserved,reserved,"GLOBAL_RESERVED_SLOTS"),
            (role_limit,global_limit,"MIXED"),
            (role_limit,role_limit.replace("general_lab_p2_once","wrong_role"),"UNKNOWN"),
            (role_limit,role_limit.replace("FATAL","ERROR"),"UNKNOWN"),
            (role_limit,role_limit+" unexpected","UNKNOWN"),
        ):
            self.assertEqual(m.aggregate_reason(agg([(v4,block(v4,first)),(v6,block(v6,second))]),a,host,secret),(expected,2))
        self.assertEqual(m.single_limit_reason(block(v4,role_limit),host,secret),"ROLE_CONNECTION_LIMIT")
        self.assertEqual(m.single_limit_reason(global_limit,host,secret),"GLOBAL_CONNECTION_LIMIT")
        self.assertEqual(m.single_limit_reason(role_limit.replace("general_lab_p2_once","wrong_role"),host,secret),"UNKNOWN")
        self.assertEqual(m.single_limit_reason(role_limit+" "+secret,host,secret),"UNKNOWN")
        self.assertEqual(m.dns_reason("failed to resolve host 'fixture.invalid': [Errno -2] Name or service not known",host,secret),"DNS_RESOLUTION")
        self.assertEqual(m.dns_reason("failed to resolve host 'wrong.invalid': [Errno -2] Name or service not known",host,secret),"UNKNOWN")

    def test_closed_error_shapes(self):
        a=m.load_auth(ROOT)
        class PgError(Exception):
            sqlstate=None
        class WithState(PgError):
            sqlstate="28P01"
        class UnknownState(PgError):
            sqlstate="SECRET_FAKE_STATE"
        class FullState(PgError):
            sqlstate="53300"
        host,secret="fixture.invalid","SYNTHETIC_SECRET"
        cases=[
            (PgError("mixed\nmessage"),"MULTILINE","ABSENT"),
            (PgError("unrecognized one line"),"SINGLE_UNKNOWN","ABSENT"),
            (WithState("timeout expired"),"SINGLE_ALLOWLIST","RECOGNIZED"),
            (UnknownState("unknown"),"SINGLE_UNKNOWN","OTHER"),
            (FullState("unknown"),"SINGLE_UNKNOWN","RECOGNIZED"),
            (PgError("prefix "+secret+"\nmessage"),"REDACTED","ABSENT"),
            (PgError("x"*2049),"MALFORMED","ABSENT"),
            (PgError("timeout expired\n"),"SINGLE_ALLOWLIST","ABSENT"),
            (PgError("\x7f"),"MALFORMED","ABSENT"),
            (RuntimeError(secret),"NON_PG","UNAVAILABLE"),
        ]
        with patch.dict(sys.modules,{"psycopg":types.SimpleNamespace(Error=PgError)}):
            for exc,expected,expected_state in cases:
                with self.subTest(expected=expected):
                    state,cat=a.error_fields(exc,host,secret)
                    state=m.extra_sqlstate(exc,state)
                    if isinstance(exc,FullState): self.assertEqual(state,"53300")
                    shape,state_shape=m.error_shape(exc,a,host,secret,cat)
                    self.assertEqual((shape,state_shape),(expected,expected_state))
                    marker=m.stop_marker("CONNECT_BEGIN",state,cat,shape,state_shape,a)
                    self.assertLessEqual(len(marker),256)
                    self.assertRegex(marker,r"^P2_DIRECT_AUTH_STOP CONNECT_BEGIN SQLSTATE=[A-Z0-9]+ CATEGORY=[A-Z_]+ ERROR_SHAPE=[A-Z_]+ SQLSTATE_SHAPE=[A-Z_]+(?: ATTEMPTS=(?:[2-8]|UNKNOWN))?$")
                    self.assertNotIn(secret,marker)
                    self.assertNotIn(host,marker)
                    self.assertNotIn("SECRET_FAKE_STATE",marker)
                    self.assertNotIn("unrecognized",marker)
                    self.assertNotIn("\n",marker)

    def test_manual_workflow_and_pins(self):
        example=(BASE/"general26-p2-direct-auth-lab.yml.example").read_text()
        self.assertIn("runs-on: ubuntu-24.04",example)
        self.assertIn("workflow_dispatch:",example)
        self.assertNotIn("pull_request:",example)
        self.assertIn("environment: lab",example)
        self.assertIn("github.run_attempt == '1'",example)
        self.assertIn("github.ref == 'refs/heads/main'",example)
        self.assertEqual({line.strip().split("secrets.",1)[1].split(" ",1)[0] for line in example.splitlines() if "secrets." in line},{"GENERAL_LAB_PGHOST","GENERAL_LAB_P2_ONCE_PASSWORD"})
        first,second=example.split("      - name: One independently authorized",1)
        self.assertNotIn("secrets.",first)
        self.assertIn("--no-index --no-deps --require-hashes",first)
        self.assertIn(hashlib.sha256((BASE/"requirements.txt").read_bytes()).hexdigest(),first)
        self.assertIn(hashlib.sha256((BASE/"direct_auth.py").read_bytes()).hexdigest(),second)
        self.assertIn("shell: python -I -B -S {0}",second)
        self.assertNotIn("pip ",second)
        compile(textwrap.dedent(second.split("        run: |\n",1)[1]),"inactive-direct-auth","exec")
        req=(BASE/"requirements.txt").read_text().splitlines()
        self.assertEqual(len(req),4)
        for line in req:
            self.assertRegex(line,r"^https://files\.pythonhosted\.org/packages/[0-9a-f/]+/[^ ]+\.whl --hash=sha256:[0-9a-f]{64}$")
        self.assertEqual((ROOT/".github/workflows/general26-p2-direct-auth-lab.yml").read_bytes(), (BASE/"general26-p2-direct-auth-lab.yml.example").read_bytes())
        proc=subprocess.run([sys.executable,"-I","-B","-S",str(BASE/"direct_auth.py")],env={},
                            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(proc.returncode,1)
        self.assertEqual(proc.stdout.strip(),b"P2_DIRECT_AUTH_STOP CONTEXT SQLSTATE=UNKNOWN CATEGORY=UNKNOWN ERROR_SHAPE=NOT_APPLICABLE SQLSTATE_SHAPE=UNAVAILABLE")
        self.assertEqual(proc.stderr,b"")
