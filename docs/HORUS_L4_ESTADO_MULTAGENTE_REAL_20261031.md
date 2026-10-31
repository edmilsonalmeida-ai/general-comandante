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
