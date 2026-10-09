# HÓRUS ANUBS v0.1.0
Workbench privado de pesquisa, totalmente separado do CoorDIA.

## Funcional e conectado ao ChatGPT
- Site privado: https://horus-anubs.edmilsonpva.chatgpt.site
- MCP: https://horus-anubs.edmilsonpva.chatgpt.site/mcp
- Plugin HÓRUS ANUBS: instalado/conectado e validado.
- Cinco ferramentas READ_ONLY; cinco testes funcionais e dois negativos PASS.
- Health HTTPS PASS; acesso anônimo bloqueado.
- Documentação: docs/DEPLOYMENT_STATUS.md.
- Evidências: sites-runtime/tests/connected-results-final.json.

## Ferramentas
- horus.timeline: ordenação de eventos explicitamente sintéticos, sem armazenamento.
- horus.host: variantes explicitamente sintéticas contra NCBI RefSNP, sem interpretação clínica.
- horus.trials: registros públicos oficiais ClinicalTrials.gov, sem elegibilidade pessoal.
- horus.evidence: metadados bibliográficos PubMed/NCBI com proveniência.
- horus.ngs.status: SCAFFOLDED_NOT_CONNECTED; accepted_real_files=false.

## Execução Node original
```bash
npm install
npm run check
npm start
```
MCP local: http://localhost:8787/mcp

## Runtime Sites
sites-runtime/src/tools.js reutiliza os handlers/schemas originais.
sites-runtime/src/worker.js adapta somente transporte e rotas ao Worker.
```bash
cd sites-runtime
npm ci
npm run build
npm run validate
node tests/validate.mjs
```
O teste local pode ser limitado pela rede; a homologação final usou o plugin remoto.
Atualizações de Site devem usar a mesma identidade .openai/hosting.json,
fonte sincronizada, build ESM e publicação owner-private.
mcp.json registra o endpoint definitivo sem credenciais.
Instalação/OAuth gerenciados pelo Sites; não criar uma conexão local paralela.

## Privacidade e limites
SANDBOX_ONLY. Não enviar prontuários, exames identificáveis, genoma real,
FASTQ/BAM/CRAM/VCF/gVCF, credenciais, cookies ou tokens.
timeline/host aceitam somente data_classification="synthetic".
Nenhum banco, persistência ou upload NGS. O rótulo synthetic não detecta dados reais.
Sem diagnóstico, elegibilidade definitiva, previsão individual de cura ou
recomendação de interrupção de TARV fora de protocolo aprovado e supervisionado.

## Correção validada
RefSNP: rota pública /variation/v0/refsnp/ substituiu a antiga rota /beta/ que retornava 404.
Histórico de testes preservado; resultados finais estão identificados explicitamente.


## Evolução v0.2
A fundação experimental está em v0.2-foundation/ na branch feat/horus-anubs-v0.2-foundation.
Arquitetura, modelo de ameaças, auditoria e protótipo local sintético com 14 testes PASS.
Ainda não publicado: identidade OAuth real no adapter, cofre persistente e bridge NGS
não foram implementados/homologados. Nenhum dado real foi habilitado.
