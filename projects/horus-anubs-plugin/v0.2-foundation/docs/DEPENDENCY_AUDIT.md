# Auditoria de dependências — 08/10/2026
Comando executado: npm audit --json, em /workspace/sites/horus-anubs.
Runtime de execução: Node v24.19.0.
Escopo: package-lock.json da v0.1 publicada (SDK 1.32.1; zod 3.25.76).
SHA-256 do lockfile: 2af5d92fe347f6975e8fdbc1136d6fba00f3dc1a2509722795586b68c02471d7.
Resultado: saída 0, auditReportVersion 2; vulnerabilities={}:
info=0, low=0, moderate=0, high=0, critical=0, total=0.
Inventário reportado: prod=95, dev=27, optional=26, total=121.

O npm audit consulta o registro configurado para avisos conhecidos de dependências.
Não certifica a aplicação, o ambiente, o gateway, o Node/OpenSSL ou a criptografia.
O protótipo v0.2 usa apenas módulos nativos Node; nenhuma dependência nova adicionada.
Não foram enviados dados pessoais ou credenciais ao registro.
Fonte: https://docs.npmjs.com/cli/v11/commands/npm-audit/
