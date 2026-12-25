"""Inactive LAB-only SciELO citation canary; no network, storage or model calls.

Only a fixed public identifier is supported. Metadata tag mappings are
candidate assumptions, not an observed SciELO machine-readable schema.
The trusted transport must enforce limits DURING I/O, not after it.
"""
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
import json
import re
import unicodedata

ARTICLE_ID = "7Vdn3TMZFLWvyPZBdWBPn6z"
URL = "https://new.scielo.br/j/es/a/" + ARTICLE_ID + "/?format=html&ilang=pt_BR&lang=pt"
DOI = "10.1590/es.288714"
PREPRINT = "10.1590/scielopreprints.11423"
JOURNAL = "Educação & Sociedade"
TITLE = "EDUCAÇÃO DIGITAL E RECONFIGURAÇÃO DO TRABALHO DOCENTE"
PUBLISHED = "2025-11-14"
PREPRINT_DATE = "2025-03-17"
MAX_BYTES = 1024*1024
TIMEOUT_SECONDS = 10
LICENSES = frozenset(f"https://creativecommons.org/licenses/by/{v}/" for v in ("3.0","4.0"))
FIELDS = {"doi","title","journal","published","license","preprint_doi","preprint_date"}
TAGS = {
    "citation_doi":"doi","citation_title":"title","citation_journal_title":"journal",
    "citation_publication_date":"published","citation_date":"published",
    "citation_preprint_doi":"preprint_doi","citation_preprint_date":"preprint_date",
    "dc.rights":"license",
}
class Refused(ValueError):
    pass

def demand(ok, reason):
    if not ok:
        raise Refused(reason)

@dataclass(frozen=True)
class Response:
    requested_url: str
    final_url: str
    status: int
    content_type: str
    content_encoding: str
    redirect_count: int
    elapsed_ms: int
    body: bytes

def unique_object(pairs):
    obj = {}
    for k, v in pairs:
        demand(k not in obj, "DUPLICATE_JSON_KEY")
        obj[k] = v
    return obj

def reject_constant(value):
    raise Refused("JSON_NONFINITE")

def field_text(value, limit=500):
    demand(type(value) is str and 0 < len(value) <= limit, "FIELD_TYPE_OR_SIZE")
    demand(not any(unicodedata.category(c).startswith("C") for c in value), "CONTROL")
    value = unicodedata.normalize("NFC"," ".join(value.split()))
    demand(bool(value) and "<" not in value and ">" not in value and "@" not in value,
           "UNSAFE_TEXT")
    return value

def doi(value):
    value = field_text(value,150).lower()
    if value.startswith("https://doi.org/"):
        value = value[16:]
    demand(re.fullmatch(r"10\.[0-9]{4,9}/[a-z0-9.-]+",value) is not None,"DOI_SHAPE")
    return value

def day(value):
    value = field_text(value,10).replace("/","-")
    demand(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value) is not None,"DATE_SHAPE")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise Refused("DATE_INVALID") from None

def normalized(name, value):
    if name in ("doi","preprint_doi"): return doi(value)
    if name in ("published","preprint_date"): return day(value)
    if name == "license":
        value = field_text(value,100)
        demand(value in LICENSES, "LICENSE_UNPROVEN")
        return value
    return field_text(value)

class Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_head = self.seen_head = self.closed = False
        self.values = {}
        self.tags = set()
        self.ignored = []
    def add(self, tag, key, val):
        demand(tag not in self.tags,"DUPLICATE_TAG")
        self.tags.add(tag)
        v = normalized(key,val)
        demand(key not in self.values or self.values[key] == v,"DIVERGENT_ALIASES")
        self.values[key] = v
    def handle_starttag(self, tag, attrs):
        if tag == "head":
            demand(not self.seen_head, "MULTIPLE_HEAD")
            self.seen_head = self.in_head = True
        if not self.in_head: return
        demand(tag != "body","BODY_BEFORE_HEAD_END")
        if tag in ("script","style","template","noscript"): self.ignored.append(tag)
        if self.ignored or tag not in ("meta","link"): return
        keys = [k for k,v in attrs]
        demand(len(keys)==len(set(keys)), "DUPLICATE_ATTR")
        a = dict(attrs)
        if tag == "meta":
            name = (a.get("name") or "").lower()
            if name in TAGS: self.add(name,TAGS[name],a.get("content"))
        elif (a.get("rel") or "").lower() == "license":
            self.add("rel_license","license",a.get("href"))
    def handle_endtag(self, tag):
        if self.in_head and tag in ("script","style","template","noscript"):
            demand(bool(self.ignored) and self.ignored[-1]==tag,"IGNORED_SECTION_MISMATCH")
            self.ignored.pop()
        if tag == "head":
            demand(self.in_head and not self.ignored,"HEAD_END")
            self.in_head = False
            self.closed = True
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag in ("script","style","template","noscript"): self.handle_endtag(tag)

def parse_offline(response):
    """Validate already bounded response, return metadata and raw digest only.

    Not an HTTP client. All transport facts supplied by trusted host; this
    function itself cannot certify TLS, timeout during I/O or real provenance.
    """
    demand(type(response) is Response,"RESPONSE_TYPE")
    r = response
    demand(r.requested_url == URL == r.final_url, "URL_NOT_ALLOWLISTED")
    demand(type(r.redirect_count) is int and r.redirect_count == 0,"REDIRECT")
    demand(type(r.status) is int and r.status == 200,"HTTP")
    demand(type(r.elapsed_ms) is int and 0 <= r.elapsed_ms <= TIMEOUT_SECONDS*1000,"TIMEOUT")
    demand(r.content_encoding in ("","identity"),"ENCODING")
    demand(r.content_type in ("text/html","text/html; charset=utf-8",
                              "application/json","application/json; charset=utf-8"),"MEDIA_TYPE")
    demand(type(r.body) is bytes and 0 < len(r.body) <= MAX_BYTES,"BODY_BOUND")
    try:
        body = r.body.decode("utf-8","strict")
    except UnicodeDecodeError:
        raise Refused("UTF8") from None
    if r.content_type.startswith("text/html"):
        p = Head()
        p.feed(body)
        p.close()
        demand(p.closed and not p.in_head, "HEAD_MISSING")
        values = p.values
    else:
        # JSON refers to normalized metadata, not an asserted live endpoint.
        try:
            obj = json.loads(body, object_pairs_hook=unique_object, parse_constant=reject_constant)
        except (ValueError, RecursionError):
            raise Refused("JSON_INVALID") from None
        demand(type(obj) is dict and set(obj)==FIELDS,"JSON_SCHEMA")
        values = {k:normalized(k,v) for k,v in obj.items()}
    demand(set(values)==FIELDS,"MISSING_META")
    demand(values["doi"]==DOI and values["journal"]==JOURNAL and
           values["published"]==PUBLISHED,"PUBLICATION_DIVERGENCE")
    demand(values["title"].casefold()==TITLE.casefold(),"TITLE_DIVERGENCE")
    demand(values["preprint_doi"]==PREPRINT and values["preprint_date"]==PREPRINT_DATE and
           values["preprint_doi"]!=values["doi"] and values["preprint_date"]<values["published"],
           "PREPRINT_DIVERGENCE")
    return {
        "schema":"scielo-citation-offline-candidate-v1","source_url":URL,
        "article_id":ARTICLE_ID,"doi":values["doi"],"title":values["title"],
        "journal":values["journal"],"published":values["published"],"year":2025,
        "license_uri":values["license"],
        "preprint":{"doi":values["preprint_doi"],"published":values["preprint_date"],
                    "relationship":"earlier_version_not_independent_study"},
        "raw_bytes":len(r.body),"raw_sha256":sha256(r.body).hexdigest(),
        "evidence":"OFFLINE_VALIDATED_ONLY","source_authenticated":False,
        "title_independently_pinned":True,
    }
