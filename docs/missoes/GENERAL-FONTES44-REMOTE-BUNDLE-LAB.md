# GENERAL Fontes — bundled private MCP LAB

Optional transport for the private OpenAI tunnel. The seven original stdio plugins remain unchanged. The bundle exposes the same 16 tools but **no provider GET permissions**, no DataJud, no paid inference, no broker grants, no personal/school data. Call results distinguish plan, user-supplied local copy and synthetic textual scoring. It is not an authenticated historical agent or production installation.

Host configuration only, after a reviewed package is installed:

```
<absolute-base-python> -I -S <absolute-repo>/scripts/general_fontes_tunnel_mcp_launcher.py <absolute-venv-python>
```

Use this fixed command as the private tunnel MCP stdio target. The launcher suppresses inherited credentials and Python environment overrides before the package interpreter starts; it does **not** provide OS-account isolation, a vault, a durable supervisor or remote client authentication. Keep the tunnel runtime key in the protected host credential store, never in configuration, tool inputs, command arguments or logs. Do not inject unreviewed dependencies into the credential process.

A running tunnel, isolated host identity, a bounded lifecycle (including process-tree termination), appropriate workspace permissions and a real representative ChatGPT call are still required. This is an inactive LAB transport candidate.
