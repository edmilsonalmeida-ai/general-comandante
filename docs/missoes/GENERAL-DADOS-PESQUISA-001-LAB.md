# GENERAL-DADOS-PESQUISA-001 — G2/G3 LAB

## Status
Prototype, not operational GO. #43 PostgreSQL broker is a separate open PR.
Do not merge or grant capabilities based only on this document.

## Integration seam
The trusted host loads its existing private ColonyRegistry manifest and verifies
the session and exact request with the host authorization policy. Only a BOUND
agent with capability research44-firecrawl and matching runtime can dispatch
the fixed public IBGE scrape. The operator must explicitly provision a scoped
Firecrawl API credential (GENERAL44_FIRECRAWL_API_KEY) and set
GENERAL44_LIVE_ALLOWED=yes only after checking plan, costs and permissions.
ChatGPT connector authentication is not transferred to an external executor.
Do not put credentials in logs, repository, PRs, agent messages or results.

The local SQLite journal reserves one credit per unique task before any network
call, persists private results and a SHA-256 receipt, and never automatically
retries uncertain provider outcomes. A reservation is not a provider-enforced
credit limit; if the API does not provide reliable actual usage, leave the task
uncertain and reconcile manually before more calls. This is single-host only;
no distributed deduplication or shared financial ledger yet.

Future host integration: authenticate through the existing #35 authority,
map the task to the sealed registry policy, persist reservation and receipt
in the authorized PostgreSQL broker/ledger using a transaction, and deliver
only a sanitized result reference to Micelio through the existing reference-only
mailbox. Do not add generic plugin dispatch or grant identities automatically.
Do not mark the Micelio journal as verified without independent evidence.

## Learning exercise
Read the public IBGE page and capture source, year, unit, HTTP status, provider
receipt, credit use, result hash and limitations. Micelio should deliver the
lesson to an authenticated agent, require the agent to reproduce the extraction
with an independent authorized session, compare results and document any
disagreement. This is a planned exercise, not evidence of delivery or learning.

## Gates
- Firecrawl: ChatGPT public source extraction already evidenced in #44.
- Independent Firecrawl: adapter implemented; credential and live test pending.
- TinyFish: browser navigation evidenced; AWS login blocked; no independent bridge.
- Data: ChatGPT configuration read verified; analysis and external executor pending.
- Scite reserved; AWS deferred; Alation blocked. No new subscriptions.
- Unit tests use fixtures only. CI and independent review required.
- PostgreSQL migration, broker wiring, external sessions, cost reconciliation,
  verified Micelio stages and homologation are not completed by this prototype.
