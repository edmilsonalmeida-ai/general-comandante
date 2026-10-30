"""GENERAL-only academic preflight. No network, models, school connectors or L4 claims."""
import argparse
import hashlib
import json
import re
from pathlib import Path

CONTRACT = 'GENERAL_ACADEMIC_PREFLIGHT_V1'


def confined(root, relative):
    root = Path(root).resolve()
    p = Path(relative)
    if p.is_absolute() or '..' in p.parts:
        raise ValueError('PATH_OUTSIDE_GENERAL')
    target = root / p
    if any(parent.is_symlink() for parent in [target, *target.parents] if parent != root):
        raise ValueError('SYMLINK_REFUSED')
    if not target.resolve().is_relative_to(root):
        raise ValueError('PATH_OUTSIDE_GENERAL')
    return target


def audit(root, manifest):
    if manifest.get('domain') != 'GENERAL' or manifest.get('document_kind') != 'academic_project':
        raise ValueError('GENERAL_ACADEMIC_SCOPE_REQUIRED')
    if manifest.get('source_domain') != 'GENERAL':
        raise ValueError('CROSS_DOMAIN_SOURCE_REFUSED')
    path = confined(root, manifest['source_path'])
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != manifest['extracted_text_sha256']:
        raise ValueError('SOURCE_HASH_MISMATCH')
    text = raw.decode('utf-8')
    checks = []

    def record(code, status, detail):
        checks.append(dict(code=code, status=status, detail=detail))

    for code, pattern in [
        ('OBJECTIVES', r'OBJETIVOS'), ('METHOD', r'METODOL'),
        ('SCHEDULE', r'CRONOGRAMA'), ('REFERENCES', r'REFERÊNCIAS'),
    ]:
        record(code, 'PRESENT' if re.search(pattern, text, re.I) else 'NOT_DETECTED',
               'Textual marker only; quality and layout require review.')
    record('UEPG_LINE', 'PRESENT' if 'Análises Socioeconômicas e Dinâmicas Regionais e Urbanas' in text else 'NOT_DETECTED',
           'Expected UEPG line; a UFU line is not equivalent.')
    for code, pattern in [('UEPG_FIRST_SUPERVISOR', r'1[ªºa]?\s*(?:OPÇÃO|ORIENTADOR)'),
                          ('UEPG_SECOND_SUPERVISOR', r'2[ªºa]?\s*(?:OPÇÃO|ORIENTADOR)'),
                          ('UEPG_INTENT_LETTER', r'CARTA DE INTEN[ÇC][ÃA]O')]:
        record(code, 'PRESENT' if re.search(pattern, text, re.I) else 'NOT_DETECTED',
               'Marker detection cannot establish formal compliance.')
    bibliography = re.split(r'\nREFERÊNCIAS\s*\n', text)[-1]
    for author, cited, listed in [('Ratts', '2003', '2001'), ('Tetila', '1994', '1993')]:
        if re.search(author + r'\s*\(' + cited, text, re.I) and re.search(author + r'.{0,240}?\b' + listed, bibliography, re.I | re.S):
            record('YEAR_CONFLICT_' + author.upper(), 'REVIEW_REQUIRED',
                   'Citation year ' + cited + ' differs from bibliography year ' + listed + '; verify original edition.')
    for code in ['CASE_DELIMITATION', 'ORIGINALITY', 'METHOD_FEASIBILITY', 'FACT_CHECK', 'VISUAL_LAYOUT']:
        record(code, 'NOT_ASSESSED_AUTOMATICALLY', 'Requires evidence-based academic or visual review.')
    return dict(contract=CONTRACT, domain='GENERAL', synthetic=False,
                extracted_text_sha256=digest, hash_scope='extracted_text_only_not_docx',
                source_reference=manifest.get('source_reference'),
                execution='OFFLINE_DETERMINISTIC_ONLY', external_calls=0, model_calls=0,
                academic_verdict='NOT_ISSUED', l4_homologation=False,
                submission_ready=False, checks=checks)


def run(root, manifest_path, output_path):
    manifest = json.loads(confined(root, manifest_path).read_text(encoding='utf-8'))
    output = confined(root, output_path)
    if output.resolve() in {confined(root, manifest_path).resolve(), confined(root, manifest['source_path']).resolve()}:
        raise ValueError('INPUT_OVERWRITE_REFUSED')
    result = audit(root, manifest)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--general-root', required=True)
    p.add_argument('--manifest', required=True)
    p.add_argument('--output', required=True)
    a = p.parse_args()
    result = run(a.general_root, a.manifest, a.output)
    print(json.dumps({k: result[k] for k in ['contract', 'domain', 'execution', 'academic_verdict', 'submission_ready']}))
