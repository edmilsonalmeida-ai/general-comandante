"""GENERAL LAB host-only staging of a pinned public plugin receipt envelope.

This is receipt metadata preservation, not proof of delivery, practice, learning,
agent identity or origin of provider bytes. The host supplies the trusted digest.
No grants, no network, no broker/enrollment/ledger writes. If the second store
fails, the orphan content remains inaccessible and can be safely staged again.
"""
from contextlib import closing
from hashlib import sha256
import json
import re
from core.b1_checkpoint import Checkpoint
from core.colony_private_content35 import PrivateContentStore

SCHEMA='general-fontes-public-evidence-v1'
KIND='ROOT_DIRECT_PLUGIN_PUBLIC_RECEIPTS'
FLAGS=frozenset(('historical_identity_bound','independent_agent_call','delivery_verified','learning_verified','raw_response_stored'))
SOURCES={
    'ibge_municipio':'https://servicodados.ibge.gov.br/api/v1/localidades/municipios/5107040',
    'sidra_populacao_2022':'https://apisidra.ibge.gov.br/values/t/4714/n6/5107040/v/93/p/2022',
    'crossref_doi':'https://api.crossref.org/works/10.1590%2F0103-1104202012408',
    'capes_catalogo':'https://dadosabertos.capes.gov.br/api/3/action/package_show?id=2021-a-2024-catalogo-de-teses-e-dissertacoes-brasil',
    'scielo_amostra':'https://articlemeta.scielo.org/api/v1/article/identifiers/?issn=2179-0892&collection=scl&limit=1&from=2025-01-01&until=2025-12-31',
    'iomat_diarios':'https://api.iomat.mt.gov.br/transparencia/v1/diarios',
    'stj_catalogo':'https://dadosabertos.web.stj.jus.br/api/3/action/package_show?id=espelhos-de-acordaos-corte-especial',
}
HEX=re.compile(r'[0-9a-f]{64}\Z')
STAMP=re.compile(r'2026-12-24T12:11:[0-5][0-9]\.\d{3}Z\Z')

def require(ok):
    if not ok: raise ValueError('Public evidence integrity or scope mismatch')

def _unique(rows):
    value={}
    for k,v in rows:
        require(k not in value); value[k]=v
    return value

def validate(raw, trusted_digest):
    require(type(raw) is bytes and 0<len(raw)<=16384 and type(trusted_digest) is str and HEX.fullmatch(trusted_digest) and sha256(raw).hexdigest()==trusted_digest)
    try: package=json.loads(raw,object_pairs_hook=_unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
    except (ValueError,UnicodeError,RecursionError): raise ValueError('Evidence JSON refused') from None
    require(type(package) is dict and set(package)=={'schema','scope','source_commit','receipt_issue','evidence_class','records','not_claims','paid_model_calls'})
    require(package['schema']==SCHEMA and package['scope']=='GENERAL_LAB_ONLY' and package['source_commit']=='cf4e552a5731ca2f2597f2cb414a12fc9fe346ba' and package['receipt_issue']=='https://github.com/edmilsonalmeida-ai/general-comandante/issues/44#issuecomment-8032508149' and package['evidence_class']==KIND and type(package['paid_model_calls']) is int and package['paid_model_calls']==0)
    flags=package['not_claims'];require(type(flags) is dict and set(flags)==FLAGS and all(v is False for v in flags.values()))
    records=package['records'];require(type(records) is list and len(records)==len(SOURCES))
    seen=set()
    for row in records:
        require(type(row) is dict and set(row)=={'tool','source','observed_at','http_status','upstream_sha256','bytes','scope','result'})
        tool=row['tool']; require(type(tool) is str and tool in SOURCES and tool not in seen and row['source']==SOURCES[tool]);seen.add(tool)
        require(type(row['http_status']) is int and row['http_status']==200 and type(row['observed_at']) is str and STAMP.fullmatch(row['observed_at']) and type(row['upstream_sha256']) is str and HEX.fullmatch(row['upstream_sha256']) and type(row['bytes']) is int and 0<row['bytes']<=524288 and row['scope']=='public_metadata_only' and type(row['result']) is dict)
    # Result contents are exactly the authorized immutable host-pinned envelope;
    # a caller-supplied unreviewed digest is not an access credential.
    return package

def _readback(store, ref, raw):
    with closing(store._connect()) as db:
        row=db.execute('SELECT length(value),value FROM content35 WHERE ref=? AND length(value)<=?',(ref,len(raw))).fetchone()
    require(row==(len(raw),raw))

def stage(store, checkpoint, raw, trusted_digest):
    if type(store) is not PrivateContentStore or type(checkpoint) is not Checkpoint:
        raise TypeError('Trusted host stores required')
    validate(raw,trusted_digest);ref='sha256:'+trusted_digest
    require(store.put(raw)==ref);_readback(store,ref,raw)
    require(checkpoint.record_verified('micelio-fontes-public-evidence-v1',trusted_digest,1,1,raw)==trusted_digest)
    require(checkpoint.verify_receipt('micelio-fontes-public-evidence-v1',trusted_digest,1,1,raw))
    return ref

def recover_for_host(store, checkpoint, raw, trusted_digest):
    if type(store) is not PrivateContentStore or type(checkpoint) is not Checkpoint:
        raise TypeError('Trusted host stores required')
    validate(raw,trusted_digest);ref='sha256:'+trusted_digest;_readback(store,ref,raw)
    require(checkpoint.verify_receipt('micelio-fontes-public-evidence-v1',trusted_digest,1,1,raw))
    return {'reference':ref,'historical_identity_bound':False,'delivery_verified':False,'learning_verified':False}
