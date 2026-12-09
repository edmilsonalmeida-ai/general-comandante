# Acionamento manual — teste sintético General ↔ DeepSeek

O disparo da chamada paga é local e explícito. Este arquivo não é um workflow
GitHub Actions: push, re-run e diagnóstico nunca disparam inferência DeepSeek.

Baixe `scripts/general_deepseek_lab.py` desta versão revisada para Downloads.
Na mesma conta Windows que abriu o executor do General, rode em PowerShell:

```powershell
python.exe -I "$HOME\Downloads\general_deepseek_lab.py" --execute
```

Sem `--execute`, o programa só verifica a configuração e o crédito. Com a
opção, revalida o histórico Geral a partir do início da missão, checa as
reservas existentes, faz a consulta oficial de crédito e reserva no banco
persistente até US$ 0,314727 (teto local agregado de US$ 2,00). É um limite,
não o custo da chamada. O banco inicial só é criado depois das verificações.
O programa envia um único caso fictício, sem ferramentas, à API DeepSeek.
Não cria chaves, não ativa recarga e não lê arquivos escolares ou jurídicos.

Retorne apenas a linha JSON final. Ela contém estado, identificador, tokens,
custo conservador registrado e, se validada, uma pergunta fictícia para Codex.
Se a resposta ou escrita for incerta, não rode novamente para tentar contornar
a reserva; o estado local impede nova tentativa. Não envie chave, JSON
de configuração ou banco.

A segunda etapa do diálogo é o Codex responder à pergunta recebida. Este
teste não libera produção nem homologa sozinho o L4. Qualquer chamada futura
deste mesmo teto, inclusive da missão #25, deve usar o mesmo banco local
`%LOCALAPPDATA%\GENERAL\general-eng-001\shared.sqlite3`, após a conciliação.
Não use um segundo banco ou um workflow pago paralelo. Tarifas revisadas
em 09/12/2026; a execução expira após 16/12/2026 (UTC).
