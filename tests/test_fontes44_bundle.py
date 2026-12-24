"""Offline negative contract tests for the credential-free remote bundle."""
import asyncio
from pathlib import Path
import importlib.util
import unittest
from general_executor.fontes44.bundle import bundle_server
from general_executor.fontes44.servidor import catalog

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("launcher", ROOT / "scripts/general_fontes_tunnel_mcp_launcher.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class TunnelBundleTest(unittest.TestCase):
    def test_allowlist_drops_secrets_and_python_paths(self):
        env = launcher.child_env({"HOME": "home", "CONTROL_PLANE_API_KEY": "fake",
            "OPENAI_API_KEY": "fake", "DEEPSEEK_API_KEY": "fake",
            "AWS_SECRET_ACCESS_KEY": "fake", "DATABASE_URL": "fake",
            "GITHUB_TOKEN": "fake", "PYTHONPATH": "fake", "PATH": "fake"}, Path("bin/python"))
        self.assertEqual(env["HOME"], "home")
        self.assertNotIn("fake", env.values())
        self.assertEqual(set(env), {"HOME", "PATH"})

    def test_registry_exact_and_no_paid_capability(self):
        tools = catalog()
        self.assertEqual(len(tools),16)
        self.assertNotIn("datajud_tjmt", [tool["name"] for tool in tools])
        self.assertNotIn("deepseek_live", [tool["name"] for tool in tools])
    @unittest.skipUnless(importlib.util.find_spec('mcp'), 'MCP SDK smoke test runs in installed venv')
    def test_server_name(self):
        self.assertEqual(bundle_server().name, "general-fontes44-lab")


if __name__ == "__main__":
    unittest.main()
