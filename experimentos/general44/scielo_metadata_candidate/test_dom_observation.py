from copy import deepcopy
import json
from pathlib import Path
import unittest
import general_scielo_metadata_candidate as m
class DomObservation(unittest.TestCase):
 def setUp(self):self.s=json.loads(Path(__file__).with_name('observed_dom_20261225.json').read_text())
 def test_observed_public_metadata(self):
  r=m.parse_observed_dom(self.s);self.assertEqual(r['doi'],m.DOI);self.assertEqual(r['published'],'2025-11-14');self.assertEqual(r['preprint']['doi'],m.PREPRINT);self.assertEqual(r['license_uri'],'https://creativecommons.org/licenses/by/4.0/');self.assertEqual(r['head_date_granularity'],'YEAR_ONLY');self.assertFalse(r['source_authenticated']);self.assertIsNone(r['raw_http_sha256']);self.assertFalse(r['live_adapter']);self.assertEqual(r['observation_digest_sha256'],m.parse_observed_dom(deepcopy(self.s))['observation_digest_sha256'])
 def test_mismatched_metadata_refuses(self):
  for key,val in [('source_url','https://example.invalid'),('issue_year','2024'),('collection_date_text','29 Fev 2025'),('preprint_date_text','14 Nov 2025'),('preprint_href','https://example.invalid'),('article_license',['https://creativecommons.org/licenses/by/3.0/']),('head_license',['https://creativecommons.org/licenses/by/4.0/'])]:
   x=deepcopy(self.s);x[key]=val
   with self.subTest(key=key),self.assertRaises(m.Refused):m.parse_observed_dom(x)
 def test_duplicate_and_altered_head_refused(self):
  for key,val in [('citation_title','wrong'),('citation_doi','10.1590/es.000000'),('dc.identifier','doi:10.1590/other'),('citation_publication_date','2025-11-14')]:
   x=deepcopy(self.s);next(a for a in x['head_meta'] if a['name']==key)['content']=val
   with self.subTest(key=key),self.assertRaises(m.Refused):m.parse_observed_dom(x)
  x=deepcopy(self.s);x['head_meta'][-1]=x['head_meta'][0];
  with self.assertRaises(m.Refused):m.parse_observed_dom(x)
 def test_absent_or_extra_private_field_refused(self):
  x=deepcopy(self.s);x['contact']='fictional@example.invalid';
  with self.assertRaises(m.Refused):m.parse_observed_dom(x)
  del x['contact'];del x['collection_date_text']
  with self.assertRaises(m.Refused):m.parse_observed_dom(x)
 def test_unicode_spaces_and_month(self):
  x=deepcopy(self.s);x['collection_date_text']='14\u00a0Nov\u00a02025';self.assertEqual(m.parse_observed_dom(x)['published'],m.PUBLISHED)
  x['collection_date_text']='14 Xyz 2025';
  with self.assertRaises(m.Refused):m.parse_observed_dom(x)
if __name__=='__main__':unittest.main()
