"""Offline-only comparator tests. No live driver, host, credentials or query."""
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import types
import unittest
from unittest.mock import patch, MagicMock

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"experimentos/winbridge01/p2_connection_comparator_candidate"
spec=importlib.util.spec_from_file_location("p2_comparator",BASE/"comparator.py")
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
            for bad in (reason+" "+SECRET, "SECRET "+reason, reason+"\n"+reason,
                        reason+" "+next(iter(m.REASONS)),wrapped.replace(HOST,"wrong.invalid"),
                        wrapped.replace("192.0.2.1",SECRET),wrapped.replace("5432","5433")):
                self.assertEqual(m.classify_message(bad,HOST,SECRET),"UNKNOWN")
        msg='could not translate host name "'+HOST+'" to address: No such host is known.'
        self.assertEqual(m.classify_message(msg,HOST,SECRET),"DNS")
        self.assertEqual(m.classify_message(msg+SECRET,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message("A"*2049,HOST,SECRET),"UNKNOWN")
        self.assertEqual(m.classify_message(SECRET,HOST,SECRET),"UNKNOWN")

    def test_sqlstate_and_output_whitelist(self):
        class DbError(Exception):
            def __init__(self,state,msg):
                super().__init__(msg);self.sqlstate=state
        with patch.dict(sys.modules,{"psycopg":types.SimpleNamespace(Error=DbError)}):
            self.assertEqual(m.error_fields(DbError("28P01",SECRET),HOST,SECRET),("28P01","UNKNOWN"))
            self.assertEqual(m.error_fields(DbError("SECRET",next(iter(m.REASONS))),HOST,SECRET),
                             ("UNKNOWN",next(iter(m.REASONS.values()))))
            self.assertEqual(m.error_fields(RuntimeError(SECRET),HOST,SECRET),("UNKNOWN","UNKNOWN"))
        self.assertEqual(m.parse_child(0,b"P2_COMPARATOR_MATCH\r\n",b""),m.MATCH)
        msg=m.stop("CONNECT_BEGIN","08006","TLS_EOF")
        self.assertEqual(m.parse_child(1,(msg+"\n").encode(),b""),msg)
        for raw in ((msg+" "+SECRET+"\n").encode(),b"P2_COMPARATOR_MATCH\nextra",
                    b"P2_COMPARATOR_STOP CONNECT_BEGIN SQLSTATE=SECRET CATEGORY=UNKNOWN\n"):
            self.assertIsNone(m.parse_child(1,raw,b""))
        self.assertIsNone(m.parse_child(0,b"P2_COMPARATOR_MATCH\n",SECRET.encode()))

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
        pg.connect.assert_called_once_with(host=HOST,port=5432,dbname="general_lab",user="general35_host",
            password=SECRET,sslmode="verify-full",sslrootcert="system",channel_binding="require",
            gssencmode="disable",prepare_threshold=None,connect_timeout=15,autocommit=True,
            options="-c default_transaction_read_only=on",application_name="GENERAL26-P2-connection-comparator")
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
                if key=="GENERAL_LAB_P2_ONCE_PASSWORD":
                    raise AssertionError("forbidden value read")
                return super().__getitem__(key)
        env=Guarded(SYSTEMROOT="fixture",GENERAL_LAB_P2_ONCE_PASSWORD=SECRET)
        self.assertNotIn("GENERAL_LAB_P2_ONCE_PASSWORD",m.child_environment(env))
        pins=json.loads((BASE/"source_pins.json").read_text())
        self.assertEqual(len(pins),23)
        for name,digest in pins.items():
            self.assertEqual(hashlib.sha256((ROOT/name).read_bytes()).hexdigest(),digest)
        self.assertFalse((ROOT/".github/workflows/general26-p2-connection-comparator-lab.yml").exists())
        proc=subprocess.run([sys.executable,"-I","-B","-S",str(BASE/"comparator.py"),"parent"],
                            env={"SYSTEMROOT":"fixture"},stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,timeout=20)
        self.assertEqual(proc.returncode,1);self.assertEqual(proc.stdout.strip(),m.stop("CONTEXT").encode())
        self.assertEqual(proc.stderr,b"")
