import unittest
from unittest.mock import patch
from backend.pipeline import validate,SECTIONS,generate,collect
from datetime import datetime,timezone
class ValidationTests(unittest.TestCase):
 def fixture(self):
  source=dict(id='s',publisher='Official',url='https://example.org/report',published_at='2026-12-22T06:00:00+00:00',text='Evidence says revenue is 10 million.',primary=True)
  def item(i): return dict(id=str(i),category='Science',headline='A fact',summary='Evidence says revenue is 10 million.',why_it_matters='Context',event_date=None,source_ids=['s'],evidence_quotes=[dict(source_id='s',quote=source['text'])])
  return dict(edition_date='2026-12-22',sections=[dict(name=n,items=[item(1),item(2)] if i==6 else []) for i,n in enumerate(SECTIONS)]),[source]
 def test_one_failed_feed_does_not_stop_others(self):
  config=dict(sources=[dict(url='https://example.org/a',publisher='A',approved=True,permission_note='test'),dict(url='https://example.org/b',publisher='B',approved=True,permission_note='test')],weights=dict(freshness=.15,originality=.1))
  xml=('<rss><channel><item><title>Report</title><link>https://example.org/report</link><pubDate>Tue, 22 Dec 2026 06:00:00 GMT</pubDate><description>'+('Permitted evidence. '*12)+'</description></item></channel></rss>').encode()
  with patch('backend.pipeline.request',side_effect=[RuntimeError(),xml]):
   self.assertEqual(len(collect(config,datetime(2026,12,22,12,tzinfo=timezone.utc))),1)
 def test_global_edition_is_complete_and_sourced(self):
  import json
  from pathlib import Path
  r=json.loads((Path(__file__).resolve().parents[1]/'backend/global-edition-review.json').read_text())
  edition=validate(r['edition'],r['evidence'],r['edition']['edition_date'])
  self.assertEqual([len(s['items']) for s in edition['sections']],[5,5,3,3,1,6,2])
  self.assertGreaterEqual(sum(bool(a.get('image')) for s in edition['sections'] for a in s['items']),10)
  for s in edition['sections']:
   for a in s['items']:
    if a.get('image'):
     self.assertTrue(a['image']['credit'])
     self.assertTrue(a['image']['source_url'].startswith('https://'))
 def test_valid(self):
  e,s=self.fixture();self.assertEqual(len(validate(e,s,'2026-12-22',2)['sources']),1)
 def test_invented_source_rejected(self):
  e,s=self.fixture();e['sections'][-1]['items'][0]['source_ids']=['fake']
  with self.assertRaises(ValueError):validate(e,s,'2026-12-22',2)
 def test_unsupported_number(self):
  e,s=self.fixture();e['sections'][-1]['items'][0]['summary']='Revenue 999 million'
  with self.assertRaises(ValueError):validate(e,s,'2026-12-22',2)
 def test_order(self):
  e,s=self.fixture();e['sections'].reverse()
  with self.assertRaises(ValueError):validate(e,s,'2026-12-22',2)
 def test_no_invented_quote(self):
  e,s=self.fixture();e['sections'][-1]['items'][0]['evidence_quotes'][0]['quote']='made up'
  with self.assertRaises(ValueError):validate(e,s,'2026-12-22',2)
 def test_exactly_two_facts(self):
  e,s=self.fixture();e['sections'][-1]['items'].pop()
  with self.assertRaises(ValueError):validate(e,s,'2026-12-22',1)
 def test_provider_failure_has_no_retry(self):
  with patch.dict('os.environ',AI_PROVIDER='groq',AI_MODEL='test',AI_API_KEY='test'),patch('backend.pipeline.request',side_effect=RuntimeError('quota')) as call:
   with self.assertRaises(RuntimeError):generate([],'2026-12-22',dict(max_calls=1,max_retries=0,max_input_chars=20000,max_output_tokens=100),[])
   self.assertEqual(call.call_count,1)
if __name__=='__main__':unittest.main()
