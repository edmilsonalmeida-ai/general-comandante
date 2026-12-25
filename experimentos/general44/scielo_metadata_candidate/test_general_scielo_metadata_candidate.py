import json, unittest
from dataclasses import replace
from general_scielo_metadata_candidate import *

# Synthetic values: not captured source document.
META={"doi":DOI,"title":TITLE,
      "journal":JOURNAL,"published":PUBLISHED,
      "license":"https://creativecommons.org/licenses/by/4.0/",
      "preprint_doi":PREPRINT,"preprint_date":PREPRINT_DATE}
HTML=("<!doctype html><html><head>"+
      "".join('<meta name="'+k+'" content="'+META[v]+'">' for k,v in TAGS.items()
              if k not in ("dc.rights","citation_date"))+
      '<link rel="license" href="'+META["license"]+'">'+
      '<meta name="citation_author_email" content="fixture@example.invalid">'+
      '</head><body>NOT STORABLE FIXTURE BODY</body></html>')
BASE=Response(URL,URL,200,"text/html; charset=utf-8","identity",0,10,HTML.encode())
class TestCandidate(unittest.TestCase):
    def test_html(self):
        x=parse_offline(BASE)
        self.assertEqual(x["doi"],DOI)
        self.assertEqual(x["raw_sha256"],sha256(BASE.body).hexdigest())
        self.assertEqual(x["preprint"]["doi"],PREPRINT)
        self.assertFalse(x["source_authenticated"])
        self.assertTrue(x["title_independently_pinned"])
        self.assertNotIn("fixture@example",str(x))
        self.assertNotIn("NOT STORABLE",str(x))
    def test_json(self):
        r=replace(BASE,content_type="application/json",
                  body=json.dumps(META,ensure_ascii=False).encode())
        self.assertEqual(parse_offline(r)["title"],META["title"])
    def test_transport(self):
        for changes in ({"requested_url":URL+"&q=foo"},{"final_url":"https://evil.invalid"},
                        {"redirect_count":1},{"redirect_count":False},{"status":302},
                        {"elapsed_ms":10001},{"elapsed_ms":True},{"content_encoding":"gzip"},
                        {"content_type":"application/pdf"},{"body":b""},
                        {"body":b"x"*(MAX_BYTES+1)},{"body":b"\xff"}):
            with self.subTest(changes=list(changes)),self.assertRaises(Refused):
                parse_offline(replace(BASE,**changes))
    def html_refuse(self, text):
        with self.assertRaises(Refused): parse_offline(replace(BASE,body=text.encode()))
    def test_license_unknown_missing(self):
        for v in ("https://creativecommons.org/licenses/by-nc/4.0/",
                  "Creative Commons Attribution", "https://evil.invalid/licenses/by/4.0/"):
            self.html_refuse(HTML.replace(META["license"],v))
        self.html_refuse(HTML.replace('<link rel="license" href="'+META["license"]+'">',""))
    def test_doi_manipulation(self):
        for v in ("10.1590/es.999999", DOI+"?x=y","https://doi.org/"+DOI+"/other"):
            self.html_refuse(HTML.replace(DOI,v))
    def test_pub_and_version(self):
        for field,v in (("journal","Unknown"),("published","2025-12-01"),
                        ("preprint_date","2025-11-14"),("preprint_doi",DOI)):
            self.html_refuse(HTML.replace(META[field],v))
    def test_duplicate_and_contradictory(self):
        self.html_refuse(HTML.replace("</head>",'<meta name="citation_doi" content="'+DOI+'"></head>'))
        self.html_refuse(HTML.replace("</head>",'<meta name="citation_date" content="2026-01-01"></head>'))
        self.html_refuse(HTML.replace('name="citation_doi"', 'name="citation_doi" name="unused"'))
        self.html_refuse(HTML.replace("</head>",'<link rel="license" href="'+META["license"]+'"></head>'))
    def test_unknown_body_schema(self):
        for h in ("<html><body>error</body></html>",
                  HTML.replace("<head>","<head><body>"),
                  HTML.replace("<head>","<head><template><style></style>").replace("</head>","</template></head>"),
                  HTML.replace("</head>","</head><head></head>")):
            self.html_refuse(h)
    def test_json_schema(self):
        for x in (dict(META,abstract="do not ingest"),{k:v for k,v in META.items() if k!="license"},
                  dict(META,published=2025),dict(META,title=[]),dict(META,title="foo@example.invalid")):
            with self.assertRaises(Refused):
                parse_offline(replace(BASE,content_type="application/json",body=json.dumps(x).encode()))
        with self.assertRaises(Refused):
            parse_offline(replace(BASE,content_type="application/json",
                                  body=b'{"doi":"first","doi":"second"}'))
    def test_title_divergent(self):
        self.html_refuse(HTML.replace(META["title"],"Título divergente"))
        r=replace(BASE,body=HTML.replace(META["title"],TITLE.lower()).encode())
        self.assertEqual(parse_offline(r)["title"],TITLE.lower())
    def test_nonfinite_json(self):
        for constant in ("NaN","Infinity","-Infinity"):
            with self.subTest(constant=constant),self.assertRaisesRegex(Refused,"JSON_INVALID"):
                body=json.dumps(META,ensure_ascii=False).replace(json.dumps(TITLE,ensure_ascii=False),constant)
                parse_offline(replace(BASE,content_type="application/json",body=body.encode()))
            with self.assertRaisesRegex(Refused,"JSON_NONFINITE"):
                reject_constant(constant)
    def test_title_control(self):
        self.html_refuse(HTML.replace(META["title"],"bad &#x0A; name@example.invalid"))
    def test_same_date_alias(self):
        r=replace(BASE,body=HTML.replace("</head>",'<meta name="citation_date" content="2025/11/14"></head>').encode())
        self.assertEqual(parse_offline(r)["published"],PUBLISHED)
    def test_doi_url_alias(self):
        r=replace(BASE,body=HTML.replace(DOI,"https://doi.org/"+DOI).encode())
        self.assertEqual(parse_offline(r)["doi"],DOI)
