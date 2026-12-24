"""Offline tests for executor auth preflight — no network, no secrets."""
import json
import unittest
from io import StringIO
from contextlib import redirect_stdout

from general_executor.executor_auth_preflight import (
    check_host_pg_plane,
    check_lab_authority_offline,
    check_provider_keys,
    check_runner,
    check_tunnel_plane,
    main,
    run_preflight,
)
from general_executor.__main__ import main as package_main


class ExecutorAuthPreflightTests(unittest.TestCase):
    def test_empty_env_reports_missing_not_ready(self):
        report = run_preflight(env={}, require_windows_lab=False)
        self.assertEqual(report["paid_calls"], 0)
        self.assertFalse(report["secrets_echoed"])
        self.assertIn("lab_authority", report["ready"])
        self.assertIn("openai_api_key", report["missing"])
        self.assertIn("deepseek_api_key", report["missing"])
        self.assertIn("tunnel_control_plane", report["missing"])
        self.assertIn("postgres_host_auth", report["missing"])
        self.assertIn("tunnel_workflow", report["matrix"])

    def test_tunnel_shape_ready(self):
        env = {
            "CONTROL_PLANE_API_KEY": "sk-" + "a" * 40,
            "CONTROL_PLANE_TUNNEL_ID": "tunnel_" + "ab" * 16,
        }
        st = check_tunnel_plane(env)
        self.assertEqual(st.status, "READY")

    def test_tunnel_shape_blocked_on_whitespace(self):
        env = {
            "CONTROL_PLANE_API_KEY": "sk-bad key",
            "CONTROL_PLANE_TUNNEL_ID": "tunnel_" + "ab" * 16,
        }
        st = check_tunnel_plane(env)
        self.assertEqual(st.status, "BLOCKED")

    def test_host_pg_shape_ready(self):
        env = {
            "GENERAL_LAB_PGHOST": "ep-test-123.region.aws.neon.tech",
            "GENERAL_LAB_HOST_PASSWORD": "x" * 32,
        }
        st = check_host_pg_plane(env)
        self.assertEqual(st.status, "READY")

    def test_provider_key_shapes(self):
        env = {
            "OPENAI_API_KEY": "sk-" + "b" * 40,
            "DEEPSEEK_API_KEY": "sk-" + "c" * 40,
        }
        planes = {p.plane: p.status for p in check_provider_keys(env)}
        self.assertEqual(planes["openai_api_key"], "READY")
        self.assertEqual(planes["deepseek_api_key"], "READY")

    def test_lab_authority_offline_ready(self):
        st = check_lab_authority_offline()
        self.assertEqual(st.status, "READY")

    def test_bootstrap_ok_when_key_and_authority(self):
        env = {"GENERAL_DEEPSEEK_API_KEY": "sk-" + "d" * 40}
        report = run_preflight(env=env)
        self.assertTrue(report["bootstrap_ok"])
        self.assertIn("deepseek_api_key", report["ready"])
        self.assertIn("lab_authority", report["ready"])

    def test_runner_windows_lab_gate(self):
        st = check_runner({"RUNNER_NAME": "other"}, require_windows_lab=True)
        self.assertEqual(st.status, "BLOCKED")

    def test_cli_json_and_no_secret_leak(self):
        buf = StringIO()
        with redirect_stdout(buf):
            code = main([])
        self.assertEqual(code, 0)
        out = buf.getvalue()
        data = json.loads(out)
        self.assertEqual(data["event"], "GENERAL_EXECUTOR_AUTH_PREFLIGHT")
        self.assertNotIn("sk-", out)

    def test_package_main_auth(self):
        buf = StringIO()
        with redirect_stdout(buf):
            code = package_main(["auth"])
        self.assertEqual(code, 0)
        self.assertIn("GENERAL_EXECUTOR_AUTH_PREFLIGHT", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
