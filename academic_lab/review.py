"""Validate source-linked academic findings and render a GENERAL-only review.

The reviewer supplies interpretations. This program checks evidence binding,
not semantic truth, scholarly originality or reviewer independence.
"""
import argparse
import hashlib
import json
import re
from audit import audit, confined

CRITERIA = {'delimitation', 'originality', 'method', 'bibliography', 'alignment', 'feasibility'}


def normalized(text):
    return re.sub(r'\s+', ' ', text).strip()


def consolidate(root, manifest, reviews):
    preflight = audit(root, manifest)
    text = confined(root, manifest['source_path']).read_text(encoding='utf-8')
    normalized_source = normalized(text)
    source_hash = preflight['extracted_text_sha256']
    if not reviews:
        raise ValueError('REVIEW_REQUIRED')
    findings = []
    reviewers = []
    seen = set()
    for review in reviews:
        if review.get('domain') != 'GENERAL' or review.get('source_domain') != 'GENERAL':
            raise ValueError('CROSS_DOMAIN_REVIEW_REFUSED')
        if review.get('extracted_text_sha256') != source_hash:
            raise ValueError('REVIEW_SOURCE_MISMATCH')
        if review.get('provenance') not in {'SESSION_ASSISTANT', 'IMPORTED_HUMAN', 'IMPORTED_MODEL'}:
            raise ValueError('REVIEW_PROVENANCE_REQUIRED')
        reviewer = review.get('reviewer_id')
        if not isinstance(reviewer, str) or not reviewer or reviewer in seen:
            raise ValueError('UNIQUE_REVIEWER_REQUIRED')
        seen.add(reviewer)
        if review.get('independent') is not False:
            raise ValueError('INDEPENDENCE_NOT_ATTESTABLE')
        if review.get('academic_approval') is not False:
            raise ValueError('ACADEMIC_APPROVAL_NOT_ATTESTABLE')
        items = review.get('findings')
        if not isinstance(items, list) or not items:
            raise ValueError('FINDINGS_REQUIRED')
        coverage = set()
        for finding in items:
            criterion = finding.get('criterion')
            if criterion not in CRITERIA:
                raise ValueError('UNKNOWN_CRITERION')
            coverage.add(criterion)
            if finding.get('status') not in {'STRENGTH', 'REVISION_REQUIRED', 'UNRESOLVED'}:
                raise ValueError('INVALID_FINDING_STATUS')
            if any(not isinstance(finding.get(k), str) or not finding[k].strip()
                   for k in ['observation', 'action', 'evidence_quote']):
                raise ValueError('FINDING_DETAILS_REQUIRED')
            quote = normalized(finding['evidence_quote'])
            if len(quote) < 20 or quote not in normalized_source:
                raise ValueError('EVIDENCE_NOT_FOUND')
            findings.append(dict(finding, reviewer_id=reviewer,
                                 evidence_validation='QUOTE_FOUND_WHITESPACE_NORMALIZED',
                                 interpretation_validation='HUMAN_REVIEW_REQUIRED'))
        if coverage != CRITERIA:
            raise ValueError('INCOMPLETE_CRITERIA_COVERAGE')
        reviewers.append({'reviewer_id': reviewer, 'provenance': review['provenance'],
                          'independence_verified': False})
    revision_count = sum(f['status'] == 'REVISION_REQUIRED' for f in findings)
    return {'contract': 'GENERAL_ACADEMIC_REVIEW_V1', 'domain': 'GENERAL',
            'source_reference': manifest.get('source_reference'),
            'extracted_text_sha256': source_hash,
            'hash_scope': 'extracted_text_only_not_docx',
            'preflight': preflight, 'reviews': reviewers, 'findings': findings,
            'revision_findings': revision_count, 'criteria_covered': sorted(CRITERIA),
            'external_calls': 0, 'model_api_calls': 0,
            'mode': 'OFFLINE_CONSOLIDATION_OF_SUPPLIED_REVIEWS',
            'independent_review': False, 'multi_model_execution': False,
            'semantic_validation': 'NOT_AUTOMATED', 'academic_approval': False,
            'l4_homologation': False, 'submission_ready': False}


def render(result):
    labels = dict(delimitation='Delimitação', originality='Originalidade', method='Metodologia',
                  bibliography='Bibliografia', alignment='Adequação', feasibility='Viabilidade')
    lines = ['# GENERAL — revisão acadêmica do pré-projeto', '',
             'Fonte e versão: consultar referência e hash abaixo.', '',
             'Consolidação de pareceres fornecidos; evidências textuais conferidas pelo programa. '
             'Não é revisão independente, execução multi-modelo ou homologação L4.', '',
             'Resultado: ' + str(len(result['findings'])) + ' achados fornecidos; ' + str(result['revision_findings']) + ' solicitações de revisão. Sem veredito acadêmico automático.', '',
             'Fonte: ' + str(result['source_reference']),
             'SHA-256 do texto extraído: ' + result['extracted_text_sha256'], '']
    for i, f in enumerate(result['findings'], 1):
        lines += [f"## {i}. {labels[f['criterion']]} — {f['status']}", '',
                  f['observation'], '', 'Evidência no projeto:', '',
                  '> ' + normalized(f['evidence_quote']), '', 'Ação: ' + f['action'], '']
    lines += ['## Limites da execução', '',
              'O programa validou a presença das citações e seu vínculo com o texto. '
              'A interpretação de cada trecho continua sendo do revisor. '
              'As evidências não comprovam que todos os erros foram encontrados. '
              'Não houve alteração do manuscrito nem envio a APIs externas.', '']
    return '\n'.join(lines)


def run_review(root, manifest_path, review_paths, output_dir):
    manifest_file = confined(root, manifest_path)
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    review_files = [confined(root, p) for p in review_paths]
    reviews = [json.loads(p.read_text(encoding='utf-8')) for p in review_files]
    result = consolidate(root, manifest, reviews)
    outputs = [confined(root, output_dir + '/review.json'), confined(root, output_dir + '/review.md')]
    inputs = {manifest_file.resolve(), confined(root, manifest['source_path']).resolve(),
              *(p.resolve() for p in review_files)}
    if any(p.resolve() in inputs for p in outputs):
        raise ValueError('INPUT_OVERWRITE_REFUSED')
    for p, body in zip(outputs, [json.dumps(result, ensure_ascii=False, indent=2)+'\n', render(result)]):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--general-root', required=True)
    p.add_argument('--manifest', required=True)
    p.add_argument('--review', action='append', required=True)
    p.add_argument('--output-dir', required=True)
    a = p.parse_args()
    r = run_review(a.general_root, a.manifest, a.review, a.output_dir)
    print(json.dumps({k:r[k] for k in ['contract','criteria_covered','revision_findings',
                                     'independent_review','multi_model_execution']}))
