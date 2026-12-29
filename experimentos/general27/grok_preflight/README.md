# GENERAL #27 — Pré-voo só-Grok (Grok Build CLI, cota da assinatura X)

LAB_ONLY. OPERATIONAL_GO=false. WRITE_ESCOLAR=NO_GO.

Espelha o pré-voo só-Codex da P5 (`codex_preflight_lab`), em workflow próprio
`.github/workflows/general27-grok-preflight-lab.yml`, job `grok_preflight_lab`, modo `grok_preflight`.
O workflow da P5, a rota paga, o permit, o Neon e o DeepSeek não são tocados nem alcançados.

## O que o pré-voo faz

- Carrega `grok_session.py` e `grok_preflight.py` pelo SHA exato do commit, via ZIP oficial do codeload,
  conferindo o SHA-256 de cada arquivo (mesmo mecanismo da #197). Não usa checkout do Windows.
- Exige `main`, ator = dono, primeira tentativa, runner `GENERAL-LAB-WINDOWS`, ambiente `lab`.
- Recusa se houver `XAI_API_KEY`/`GROK_CODE_XAI_API_KEY` ou qualquer secret P2/P5 no ambiente.
- Confere a versão da CLI (`grok.exe --version`, mínimo 1.0.0).
- Faz exatamente UMA chamada headless com prompt sintético fixo pedindo `{"preflight":"ok"}`,
  em pasta temporária vazia, com `--session-id` escolhido pelo próprio pré-voo, `--no-auto-update`,
  `--disable-web-search`, `--no-subagents`, `--no-memory`, `--no-plan`, `--max-turns 2` e uma lista de
  ferramentas bloqueadas. Nunca usa `--always-approve`/`--yolo`. Timeout de 85 s, sem retry, sem fallback.
- Prova o modelo pela linha `system`/`init` da saída `streaming-messages-json` da nova sessão e pelo
  `summary.json` que a CLI grava para essa mesma sessão, aberto só para leitura pelo caminho exato.
  Modelos aceitos: `grok-4.7`, `grok-4.6`, `grok-4.5`. Composer e modelos de terceiros => STOP.
- Exige `apiKeySource == "oauth"` (login da assinatura). Custo positivo informado pela CLI => STOP.
- Não lê nem copia credenciais (`auth.json` nunca é aberto).

## Limites conhecidos

- A CLI não tem opção para desligar todas as ferramentas: leituras, grep e busca web são aprovados
  automaticamente mesmo sem `--always-approve`. Por isso qualquer evento de ferramenta na saída gera
  `GROK_TOOL_REQUESTED`. Hooks globais em `~/.grok/hooks` não podem ser desligados por flag.
- A CLI não informa se a chamada consumiu a cota semanal ou crédito pré-pago. O dono confere a página
  de uso da conta.
- O registro local é escrito pelo cliente e não atesta o modelo no servidor.
