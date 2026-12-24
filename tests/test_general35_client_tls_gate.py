"""The LAB host gate is tested against actual disposable TLS, never Neon secrets."""
import os
import pathlib
import shutil
import socket
import subprocess
import tempfile
import unittest
from core import general35_client_tls as gate

ROLE=dict(role_matches=True,session_matches=True,database_matches=True,transaction_read_only=True,default_read_only=True,login_restricted=True,backend_ssl_row=True,backend_ssl=False)
class HostTlsGateTests(unittest.TestCase):
    def test_json_strictness(self):
        import json
        self.assertEqual(gate._parse(json.dumps(ROLE).encode()),ROLE)
        for data in (b'{"role_matches":true,"role_matches":false}', b'{invalid}', b'[]', json.dumps(dict(ROLE,backend_ssl=0)).encode(),json.dumps(dict(ROLE,secret="fixture")).encode()):
            with self.subTest(data=data), self.assertRaises(gate.HostGateError): gate._parse(data)
    def test_composed_predicates_fail_closed(self):
        report=dict(ROLE,client_tls_confirmed=True,libpq_verify_full_connection_succeeded=True,password_authentication_confirmed=True,provider_calls=0,binding_proven=False)
        self.assertTrue(gate.passed(report))
        for key in (gate.SQL_KEYS-{"backend_ssl"})|{"client_tls_confirmed","libpq_verify_full_connection_succeeded","password_authentication_confirmed"}:
            with self.subTest(key=key): self.assertFalse(gate.passed(dict(report,**{key:False})))
        self.assertFalse(gate.passed(dict(report,provider_calls=1)))
        self.assertFalse(gate.passed(dict(report,binding_proven=True)))
        self.assertFalse(gate.passed(dict(report,backend_ssl="false")))
    def test_load_real_libpq(self):
        self.assertIsNotNone(gate._library())

@unittest.skipUnless(os.environ.get("GENERAL35_TEST_PG_BIN"),"local PostgreSQL binaries not configured")
class RealLocalTlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix="general35-tls-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=pathlib.Path(cls.tmp.name)
        cls.pg=pathlib.Path(os.environ["GENERAL35_TEST_PG_BIN"])
        cls.data=cls.root/"data"
        with socket.socket() as s:
            s.bind(("127.0.0.1",0))
            cls.port=str(s.getsockname()[1])
        for name in ("server","wrong"):
            cls._cmd([shutil.which("openssl") or "openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost","-keyout",str(cls.root/(name+".key")),"-out",str(cls.root/(name+".crt"))])
            (cls.root/(name+".key")).chmod(0o600)
        cls._cmd([str(cls.pg/"initdb"),"-D",str(cls.data),"-A","trust","-U","postgres","--no-locale"])
        (cls.data/"pg_hba.conf").write_text("local all all trust\nhostssl all all 127.0.0.1/32 scram-sha-256\n",encoding="utf-8")
        with (cls.data/"postgresql.conf").open("a",encoding="utf-8") as cfg:
            cfg.write(f"\nlisten_addresses = '127.0.0.1'\nport = {cls.port}\nunix_socket_directories = '{cls.root}'\nssl = on\nssl_cert_file = '{cls.root / 'server.crt'}'\nssl_key_file = '{cls.root / 'server.key'}'\n")
        cls._cmd([str(cls.pg/"pg_ctl"),"-D",str(cls.data),"-l",str(cls.root/"server.log"),"-w","-t","15","start"])
        cls.addClassCleanup(cls._stop)
        cmd=[str(cls.pg/"psql"),"-X","-w","-h",str(cls.root),"-p",cls.port,"-U","postgres","-d","postgres","-v","ON_ERROR_STOP=1","-c"]
        cls._cmd([*cmd,"CREATE ROLE general35_host LOGIN NOINHERIT PASSWORD 'fixture_only_password'"])
        cls._cmd([*cmd,"CREATE DATABASE general_lab"])
    @staticmethod
    def _cmd(cmd):
        result=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
        if result.returncode != 0: raise RuntimeError("TLS fixture command failed")
    @classmethod
    def _stop(cls):
        subprocess.run([str(cls.pg/"pg_ctl"),"-D",str(cls.data),"-w","-t","15","-m","immediate","stop"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30)
    def connect(self,host="localhost",ca="server",password="fixture_only_password"):
        return gate._connect_and_query(host,self.port,password,str(self.root/(ca+".crt")),_fixture_hostaddr="127.0.0.1")
    def test_actual_verified_tls(self):
        report=self.connect()
        self.assertTrue(gate.passed(report))
        self.assertTrue(report["backend_ssl"])
        self.assertTrue(report["client_tls_confirmed"])
        self.assertTrue(report["password_authentication_confirmed"])
    def test_wrong_hostname_rejected(self):
        with self.assertRaisesRegex(gate.HostGateError,"connection_or_certificate_failed"): self.connect(host="wrong.invalid")
    def test_wrong_ca_rejected(self):
        with self.assertRaisesRegex(gate.HostGateError,"connection_or_certificate_failed"): self.connect(ca="wrong")
    def test_wrong_password_rejected(self):
        with self.assertRaisesRegex(gate.HostGateError,"connection_or_certificate_failed"): self.connect(password="wrong_fixture")
if __name__ == "__main__": unittest.main()
