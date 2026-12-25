# SciELO fixed-identifier metadata candidate — GENERAL #44

LAB offline only; not a live HTTP adapter, not installed in the plugin.
The actual editorial page observation is documented in #44 comment
8069519991. The public Crossref plugin independently confirmed the article
title and DOI in comment 8071256211; that pin confirms one metadata field,
not SciELO transport, license version or authorship. Separate preprint DOI
reported by editorial source is not counted as an independent study.

A single bounded unauthenticated HTTPS GET by the reviewer to the fixed
official SciELO URL failed DNS resolution (gaierror) before HTTP. No response,
raw body, hash or retry. Do not infer outage or bypass network restrictions.
Metadata tag mappings, JSON shape and exact license URI version must be
confirmed against legitimate actual source before any publication.
No raw HTML/text, PDF, personal contacts or account identifiers are retained.
Response contains minimum fields, body digest for fixture correlation,
OFFLINE_VALIDATED_ONLY and source_authenticated=false.

Run in this directory:
`env -i PATH=/usr/bin:/bin python3 -B -m unittest -v test_general_scielo_metadata_candidate`

14/14 groups passed, with synthetic fixtures (not recovered source bodies).
Exact DOI, title, journal/date, preprint relationship fields and license
allowlist, limits, redirect refusal, duplicate tags/JSON and invalid
metadata tests. Transport must enforce byte/time bounds DURING I/O and
provide authentic provenance; this parser cannot certify either. No network
client, provider calls, costs, trigger, deployment, agent binding or general
homologation. Preserve existing 22 published tools.
