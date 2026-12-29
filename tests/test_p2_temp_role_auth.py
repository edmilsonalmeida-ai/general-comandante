"""Offline-only comparator tests. No live driver, host, credentials or query."""
import hashlib
import textwrap
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch, MagicMock

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/winbridge01/p2_temp_role_auth_candidate"
spec=importlib.util.spec_from_file_location("p2_temp_auth",BASE/"auth_only.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
HOST="fixture.neon.tech"
SECRET="SYNTHETIC_PASSWORD_DO_NOT_LOG"

class ComparatorTests(unittest.TestCase):
    def test_literal_classifier(self):
        for reason,category in m.REASONS.items():
            self.assertEqual(m.classify_message(reason,HOST,SECRET),category)
            wrapped='connection to server at "'+HOST+'" (192.0.2.1), port 5432 failed: '+reason
            self.assertEqual(m.classify_message(wrapped,HOST,SECRET),category)
            self.assertEqual(m.classify_message("connection failed: "+wrapped,HOST,SECRET),category)
            self.assertEqual(m.classify_message("connection is bad: "+wrapped,HOST,SECRET),category)
            self.assertEqual(m.classify_message("connection failed: connection failed: "+wrapped,HOST,SECRET),"UNKNOWN")
            for bad in (reason+" "+SECRET, "SECRET "+reason, reason+"\n"+reason,
                        reason+" "+next(iter(m.REASONS)),wrapped.replace(HOST,"wrong.invalid"),
                        wrapped.replace("192.0.2.1",SECRET),wrapped.replace("5432","5433")):
                self.assertEqual(m.classify_message(bad,HOST,SECRET),"UNKNOWN")
        msg='could not translate host name "'+HOST+'" to address: No such host is known.'
        self.assertEqual(m.classify_message(msg,HOST,SECRET),"DNS")
        self.assertEqual(m.classify_message(msg+SECRET,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message("A"*2049,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message(SECRET,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message('FATAL:  password authentication failed for user "general_lab_p2_once"',HOST,SECRET),"PASSWORD_AUTH_REFUSED")
        proxy="ERROR:  password authentication failed for user 'general_lab_p2_once'"
        self.assertEqual(m.classify_message(proxy,HOST,SECRET),"PROXY_PASSWORD_AUTH_REFUSED")
        self.assertEqual(m.classify_message(proxy.replace("general_lab_p2_once","general35_host"),HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message(proxy+" "+SECRET,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message(proxy+"\n"+proxy,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message('FATAL:  role "general_lab_p2_once" is not permitted to log in',HOST,SECRET),"ROLE_LOGIN_REFUSED")
        self.assertEqual(m.classify_message('FATAL:  password authentication failed for user "wrong"',HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message('FATAL:  password authentication failed for user "general35_host"',HOST,SECRET),"UNKNOWN")
        self.assertTrue(m.valid_gate("a"*64))
        for invalid in (None,True,"0"*64,"A"*64,"a"*63,"a"*65):
            self.assertFalse(m.valid_gate(invalid))

    def test_sqlstate_and_output_whitelist(self):
        class DbError(Exception):
            def __init__(self,state,msg):
                super().__init__(msg);self.sqlstate=state
        class Timeout(DbError): pass
        fake=types.SimpleNamespace(Error=DbError,errors=types.SimpleNamespace(ConnectionTimeout=Timeout))
        with patch.dict(sys.modules,{"psycopg":fake}):
            self.assertEqual(m.error_fields(DbError("28P01",SECRET),HOST,SECRET),("28P01","UNKNOWN"))
            self.assertEqual(m.error_fields(DbError("SECRET",next(iter(m.REASONS))),HOST,SECRET),
                             ("UNKNOWN",next(iter(m.REASONS.values()))))
            self.assertEqual(m.error_fields(RuntimeError(SECRET),HOST,SECRET),("UNKNOWN","UNKNOWN"))
            self.assertEqual(m.error_fields(Timeout(None,"connection timeout expired"),HOST,SECRET),("UNKNOWN","TIMEOUT_CLASS"))
            self.assertEqual(m.error_fields(Timeout(None,"connection timeout expired\n"+SECRET),HOST,SECRET),("UNKNOWN","UNKNOWN"))
            self.assertEqual(m.error_fields(Timeout(None,SECRET),HOST,SECRET),("UNKNOWN","UNKNOWN"))
            self.assertEqual(m.error_fields(DbError(None,"timeout expired"),HOST,SECRET),("UNKNOWN","TIMEOUT_MESSAGE"))
        import psycopg
        actual=psycopg.errors.ConnectionTimeout("connection timeout expired")
        self.assertEqual(m.error_fields(actual,HOST,SECRET),("UNKNOWN","TIMEOUT_CLASS"))
        self.assertEqual(m.error_fields(psycopg.errors.ConnectionTimeout(SECRET),HOST,SECRET),("UNKNOWN","UNKNOWN"))
        self.assertEqual(m.parse_child(0,b"P2_TEMP_AUTH_MATCH\r\n",b""),m.MATCH)
        msg=m.stop("CONNECT_BEGIN","08006","TLS_EOF")
        self.assertEqual(m.parse_child(1,(msg+"\n").encode(),b""),msg)
        for raw in ((msg+" "+SECRET+"\n").encode(),b"P2_TEMP_AUTH_MATCH\nextra",
                    b"P2_TEMP_AUTH_STOP CONNECT_BEGIN SQLSTATE=SECRET CATEGORY=UNKNOWN\n"):
            self.assertIsNone(m.parse_child(1,raw,b""))
        self.assertIsNone(m.parse_child(0,b"P2_TEMP_AUTH_MATCH\n",SECRET.encode()))

    def test_single_connect_close_and_refusals(self):
        from psycopg.pq import TransactionStatus
        def fixture():
            pg=MagicMock();con=pg.connect.return_value
            con.pgconn.ssl_in_use=True
            con.info.host=HOST;con.info.port=5432;con.info.dbname="general_lab";con.info.user=m.ROLE
            con.info.transaction_status=TransactionStatus.IDLE;con.autocommit=True;con.closed=False
            con.close.side_effect=lambda:setattr(con,"closed",True)
            return pg,con
        phases=[];pg,con=fixture()
        m.connect_and_close(pg,HOST,SECRET,phases.append)
        self.assertEqual(phases,["CONNECT_BEGIN","CONNECT_RETURNED","CONTEXT_VERIFIED","CLOSED"])
        pg.connect.assert_called_once_with(host=HOST,port=5432,dbname="general_lab",user="general_lab_p2_once",
            password=SECRET,sslmode="verify-full",sslrootcert="system",channel_binding="require",
            gssencmode="disable",prepare_threshold=None,connect_timeout=15,autocommit=True,
            options="-c default_transaction_read_only=on",application_name="GENERAL26-P2-temp-role-auth-only")
        con.close.assert_called_once();con.execute.assert_not_called();con.transaction.assert_not_called()
        for field,value in (("info.user","wrong"),("info.host","wrong"),("info.port",True),
                            ("info.dbname","wrong"),("pgconn.ssl_in_use",False),("autocommit",False),
                            ("info.transaction_status",TransactionStatus.INTRANS)):
            pg,con=fixture();phases.clear()
            parent,_,leaf=field.rpartition(".")
            setattr(getattr(con,parent) if parent else con,leaf,value)
            with self.assertRaises(m.Refusal):
                m.connect_and_close(pg,HOST,SECRET,phases.append)
            self.assertEqual(phases,["CONNECT_BEGIN","CONNECT_RETURNED"])
            pg.connect.assert_called_once();con.close.assert_called_once();con.execute.assert_not_called()
        pg,con=fixture();pg.connect.side_effect=RuntimeError(SECRET);phases.clear()
        with self.assertRaises(RuntimeError):
            m.connect_and_close(pg,HOST,SECRET,phases.append)
        self.assertEqual(phases,["CONNECT_BEGIN"]);pg.connect.assert_called_once();con.close.assert_not_called()

    def test_fixed_scope_and_prospective_source_pins(self):
        class Guarded(dict):
            def __getitem__(self,key):
                if key=="GENERAL_LAB_HOST_PASSWORD":
                    raise AssertionError("forbidden value read")
                return super().__getitem__(key)
        env=Guarded(SYSTEMROOT="fixture",GENERAL_LAB_HOST_PASSWORD=SECRET)
        self.assertNotIn("GENERAL_LAB_HOST_PASSWORD",m.child_environment(env))
        pins=json.loads((BASE/"source_pins.json").read_text())
        self.assertEqual(len(pins),24)
        for name,digest in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),digest)
        example=(BASE/"general26-p2-temp-role-auth-lab.yml.example").read_text()
        self.assertEqual(json.loads(example.split("PINS = ",1)[1].splitlines()[0]),pins)
        self.assertIn("workflow_dispatch:",example)
        self.assertIn("owner_gate_sha256:",example)
        self.assertIn("EXPIRED_PERMIT_AUTH_ONLY",example)
        self.assertIn("P2_AUTH_OWNER_GATE_SHA256",example)
        self.assertIn("environment: lab",example)
        self.assertIn("github.run_attempt == '1'",example)
        self.assertIn("github.ref == 'refs/heads/main'",example)
        self.assertNotIn("pull_request:",example)
        self.assertEqual({line.strip().split("secrets.",1)[1].split(" ",1)[0] for line in example.splitlines() if "secrets." in line}, {"GENERAL_LAB_PGHOST","GENERAL_LAB_P2_ONCE_PASSWORD"})
        for secret in ("GENERAL_LAB_HOST_PASSWORD","OWNER_PASSWORD","READER_PASSWORD","RECOVERY_PRIVKEY"):
            self.assertNotIn(secret,example)
        compile(textwrap.dedent(example.split("        run: |\n",1)[1]),"inactive-comparator-workflow","exec")
        self.assertEqual((ROOT/".github/workflows/general26-p2-temp-role-auth-lab.yml").read_bytes(),
                         (BASE/"general26-p2-temp-role-auth-lab.yml.example").read_bytes())
        proc=subprocess.run([sys.executable,"-I","-B","-S",str(BASE/"auth_only.py"),"parent"],
                            env={"SYSTEMROOT":"fixture"},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(proc.returncode,1);self.assertEqual(proc.stdout.strip(),m.stop("CONTEXT").encode())
        self.assertEqual(proc.stderr,b"")
