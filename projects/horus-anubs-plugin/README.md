# HÓRUS ANUBS v0.1

Clinical & Genomic Workbench pessoal, totalmente separado do CoorDIA.

## Estado
- MCP read-only/sandbox.
- Ferramentas: `horus.timeline`, `horus.host`, `horus.trials`, `horus.evidence`, `horus.ngs.status`.
- `horus.timeline` e `horus.host` aceitam somente dados sintéticos na v0.1.
- Nenhum dado clínico ou genômico real é persistido.
- `horus.trials` consulta a API oficial do ClinicalTrials.gov.
- `horus.evidence` consulta PubMed via NCBI E-utilities.
- `horus.host` consulta metadados RefSNP públicos do NCBI, sem interpretação clínica.
- O bridge NGS está scaffolded; arquivos reais permanecem bloqueados.

## Execução local
```bash
npm install
npm run check
npm start
```

MCP: `http://localhost:8787/mcp`

Teste:
```bash
npx @modelcontextprotocol/inspector@latest
```

## Privacidade
v0.1 é SANDBOX_ONLY para dados pessoais. Não enviar prontuários, exames identificáveis, genoma real, FASTQ/BAM/CRAM/VCF reais, credenciais ou tokens. v0.2 deverá adicionar autenticação e cofre privado criptografado antes de aceitar dados reais.


## ChatGPT Sites — publicação 08/10/2026
Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
MCP: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
Plugin ID: plugin_asdk_app_sites_ca043a36ef608191b196e88a32cbdd8a

Runtime Worker em sites-runtime/, extraído do servidor existente. Build:
```bash
cd sites-runtime
npm ci
npm run build
npm run validate
node tests/validate.mjs
```

O Site foi publicado; a v0.1 ainda NÃO foi homologada como funcional.
Health HTTPS validado. Invocações remotas aguardam instalação/OAuth.
O teste local RefSNP falhou; os demais testes locais passaram.
Veja docs/DEPLOYMENT_STATUS.md e sites-runtime/tests/*results.json.
Não configurar conexão local paralela: utilizar o plugin gerenciado pelo Sites.
