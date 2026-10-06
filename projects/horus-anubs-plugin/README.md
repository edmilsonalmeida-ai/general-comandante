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
