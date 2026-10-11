# HÓRUS ANUBS v0.1 — ChatGPT Sites deployment handoff

Use ChatGPT Work on the web, or Work/Codex on desktop.

## Goal
Create a private ChatGPT Site that hosts the HÓRUS ANUBS v0.1 MCP server and creates a personal plugin named **HÓRUS ANUBS**.

## Source
GitHub private repository:
- repo: edmilsonalmeida-ai/general-comandante
- branch: feat/horus-anubs-v0.1
- folder: projects/horus-anubs-plugin/

## Requirements
1. Import/reuse the audited MCP implementation from server.js.
2. Preserve these tool names:
   - horus.timeline
   - horus.host
   - horus.trials
   - horus.evidence
   - horus.ngs.status
3. Keep the Site/plugin private.
4. No real clinical or genomic data.
5. Use only tests/synthetic_data.json or equivalent synthetic examples.
6. All tools are READ_ONLY.
7. horus.timeline and horus.host must reject any data_classification other than synthetic.
8. horus.trials may only retrieve public ClinicalTrials.gov data.
9. horus.evidence may only retrieve public PubMed/NCBI metadata.
10. horus.ngs.status must not accept file uploads.
11. Do not add database persistence.
12. Do not add secrets unless technically required by the hosting platform itself.
13. Do not alter CoorDIA resources.

## Required runtime validation
- health endpoint or equivalent site-hosted health check
- MCP initialization
- tool discovery
- run each of the five tools
- negative test: timeline with non-synthetic classification must fail
- negative test: host with non-synthetic classification must fail
- trial lookup: NCT06805656
- trial search: HIV reservoir remission Brazil
- evidence search: HIV reservoir cure remission broadly neutralizing antibodies

## Completion
Publish the Site privately, create the associated plugin, install it on my account, and return:
- plugin name/technical id
- Site URL
- MCP endpoint if exposed by Sites
- test results
- any remaining limitation
