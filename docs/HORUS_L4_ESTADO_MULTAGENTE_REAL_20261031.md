# HÓRUS / GENERAL — estado multiagente L4 (31/10/2026)

## Autonomia real demonstrada
- Consensus: agente externo independente realizou revisão bibliográfica autônoma e gerou parecer de fontes públicas (ver parecer anexo).
- Windows GENERAL-LAB-WINDOWS: workflow DeepSeek #41201714305 executou 6/6 testes de privacidade em 31/10/2026.
- DeepSeek: API chamada NÃO executada; log confirma GENERAL_DEEPSEEK_API_KEY ausente nos secrets do repositório GENERAL. Nenhum crédito DeepSeek consumido por este ensaio.
- Cada chamada DeepSeek foi limitada a 1400 tokens de resposta por papel e 3 agentes totais (Ciência, Engenharia e Auditoria) para entrada sintética.
- Qualquer chave do CoorDIA NÃO pode ser reutilizada; criar uma chave EXCLUSIVA para GENERAL e cadastrá-la no GitHub Actions secrets do repositório GENERAL, com nome GENERAL_DEEPSEEK_API_KEY.

## Segurança dos dados reais
- 20 PDFs com 165 páginas/165 imagens já foram extraídos no ambiente privado e verificados por dois parsers; originais não alterados.
- Dados reais clínicos ou DNA NÃO saem para API do DeepSeek por esta implementação.
- O código geral nunca acessa arquivos ou câmaras CoorDIA.
- O mesmo PC hospeda runner institucional e pessoal: a verificação lógica do nome do runner NÃO demonstra isolamento físico de drives ou credenciais; dados reais não devem ser montados no runner sem segregação técnica verificada.

## Decisão
- CI sintético Windows e integridade documental local: PASS dentro do escopo comprovado.
- DeepSeek real API: NO_GO_CREDENTIAL_NOT_CONFIGURED.
- Revisão clínica e interpretação genética: NÃO HOMOLOGADOS; requerem profissionais e dados adicionais.

## Atualização de 31/10/2026 após inclusão do secret (SEM PHI)
- O usuario configurou `GENERAL_DEEPSEEK_API_KEY` em Settings > Secrets > Actions do GENERAL.
- GitHub runner confirmou a presença da variável (valor mascarado `***`) na tentativa de reexecução manual do job 124538649794, run 41201714305, novo job 124543012679.
- Execução real: 6/6 testes de privacidade PASS; DEEPSEEK_AGENT_OK CIENCIA tokens=1278. Chamada seguinte da Engenharia respondeu, mas nao foi parseavel como JSON; fim `NO_GO_AGENT_API JSONDecodeError`. A Auditoria nao foi acionada. Resultado da tentativa = FAILURE, não homologar agentes.
- Correcao testada no HEAD 96b02c5e971b144c8705ddabaccd909bfdb8f7fb: ate 6144 tokens por tentativa em high, uma alternativa low ate 4096 em caso de resposta invalida, ate 6 chamadas de API por run, e fail closed sobre dados reais. Teste remoto de seguranca #41203454518 PASS; CORE L4 #41203454542 PASS.
- Um workflow isolado de uso único foi preparado no main, com código fixado no HEAD acima, sem dados pessoais e GITHUB_TOKEN somente leitura. Commit da criação `c4d94bc3ea8e66b81d309d9bd3da8443b34eed56`; o gatilho de push foi imediatamente desligado no commit `ac4b37ff950b46b927480003ef8e85bd3b209509`, permanecendo apenas disparo manual `workflow_dispatch`.
- Limite de evidência: o conector GitHub disponível nao lista execuções de `push` ou `workflow_dispatch` por SHA. Assim, **nenhum sucesso da execução final deve ser afirmado sem id/log da execução paga**. Link do workflow: https://github.com/edmilsonalmeida-ai/general-comandante/actions/workflows/horus-deepseek-authorized-20261031.yml .
- Registro de chaves: apenas nome, jamais valor. Nenhum dado médico ou genômico foi transferido nesta execução; fixture sintética inventada.
