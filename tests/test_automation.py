import copy,json,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch
from zoneinfo import ZoneInfo
from backend.automation import budget,quality,run_pipeline,normalize_sections,supported_draft
from backend.retrieval import safe_url,text_only,attach_photos
ROOT=Path(__file__).resolve().parents[1]
class AutomationTests(unittest.TestCase):
 def complete_test_photos(self,edition,*args,**kwargs):
  for section in edition['sections']:
   if section['name']=='English Vocabulary':continue
   for article in section['items']:
    article['image']={'url':'https://upload.wikimedia.org/'+article['id']+'.jpg','source_url':'https://commons.wikimedia.org/wiki/File:'+article['id']+'.jpg','credit':'Test photographer','caption':'Test subject photograph','alt':'Test subject','license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/'}
 def setUp(self):
  self.clock=patch('backend.retrieval.time.sleep');self.clock.start();self.addCleanup(self.clock.stop)
 def fixture(self):
  r=json.loads((ROOT/'backend/global-edition-review.json').read_text());e=r['edition'];sources=r['evidence']
  for s in sources:s['kind']='world'
  for a in e['sections'][1]['items']:
   a['event_date']=e['edition_date']
   for source in sources:
    if source['id'] in a['source_ids']:source['kind']='startup'
  for a,region in zip(e['sections'][0]['items'],['Asia','Middle East','Africa','Europe','Latin America']):a['region']=region
  for a in e['sections'][5]['items']:a['usage_context']='An educational example in today’s edition.'
  return e,sources
 def test_old_startup_event_cannot_pass_using_a_freshly_published_source(self):
  e,s=self.fixture();e['sections'][1]['items'][0]['event_date']='2026-01-01'
  with self.assertRaisesRegex(ValueError,'development date outside'):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_all_five_sections_required(self):
  e,s=self.fixture();e['sections'][1]['items']=[]
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_long_articles_cannot_crowd_out_both_fact_references(self):
  evidence=[{'id':str(i),'kind':'world','text':'A real news report. '*600} for i in range(2)]+[{'id':'fact'+str(i),'kind':'fact','text':'A historical reference. '*80} for i in range(2)]
  original=len(evidence[0]['text'])
  limit=72000+len((ROOT/'backend/prompt.txt').read_text())+14000
  chosen=budget(evidence,{},dict(max_input_chars=limit))
  self.assertEqual(len([s for s in chosen if s['kind']=='fact']),2)
  self.assertTrue(all(len(s['text'])<=3500 for s in chosen))
  self.assertEqual(len(evidence[0]['text']),original)
  self.assertTrue(all('quote_candidates' in s for s in chosen))
 def test_historical_calendar_day_does_not_become_current_event_year(self):
  from backend.retrieval import collect_sources
  data={'selected':[{'year':2008,'text':'A historical event occurred.','pages':[{'title':'Historical event','extract':'An established historical reference.','content_urls':{'desktop':{'page':'https://en.wikipedia.org/wiki/Historical_event'}}}]}]}
  now=datetime(2026,12,23,tzinfo=ZoneInfo('Europe/Paris'))
  rows=collect_sources({'sources':[],'include_on_this_day':True},now,lambda *a,**k:data)
  self.assertIn('December 23, 2008',rows[0]['text'])
  self.assertNotIn('2026',rows[0]['text'])
  self.assertEqual(rows[0]['date_kind'],'reference_checked')
 def test_no_single_region_edition(self):
  e,s=self.fixture()
  for a in e['sections'][0]['items']:a['region']='Europe'
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_previous_vocabulary_rejected(self):
  e,s=self.fixture()
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5),{'terms':['Revenue']})
 def test_quotes_and_numbers_still_validated(self):
  e,s=self.fixture();e['sections'][0]['items'][0]['summary']='A false statistic of 9999999 people.'
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_unsupported_extra_article_is_discarded_without_lowering_minimums(self):
  e,s=self.fixture();bad=copy.deepcopy(e['sections'][0]['items'][0]);bad.update(id='unsupported-extra',headline='An unsupported extra report',summary='A fabricated count of 9999999 people.')
  e['sections'][0]['items'].append(bad)
  filtered,notes=supported_draft(e,s,e['edition_date'])
  self.assertTrue(notes);self.assertEqual(len(filtered['sections'][0]['items']),5)
  quality(filtered,s,e['edition_date'],dict(minimum_articles=5))
 def test_filtering_cannot_publish_an_incomplete_edition(self):
  e,s=self.fixture();e['sections'][0]['items'][0]['summary']='A fabricated count of 9999999 people.'
  filtered,notes=supported_draft(e,s,e['edition_date'])
  self.assertTrue(notes);self.assertEqual(len(filtered['sections'][0]['items']),4)
  with self.assertRaises(ValueError):quality(filtered,s,e['edition_date'],dict(minimum_articles=5))
 def test_section_order_can_be_normalized_without_new_content(self):
  e,_=self.fixture();e['sections'].reverse();normalized=normalize_sections(e)
  self.assertEqual(normalized['sections'][0]['name'],'World Today')
  self.assertEqual(len(normalized['sections'][0]['items']),5)
 def test_repeated_startup_is_removed_before_ai_audit(self):
  e,s=self.fixture();item=e['sections'][1]['items'][0];lookup={row['id']:row for row in s}
  from backend.freshness import canonical_url
  used=[canonical_url(lookup[r]['url']) for r in item['source_ids']]
  filtered,notes=supported_draft(e,s,e['edition_date'],{'startup_urls':used})
  self.assertNotIn(item['id'],[a['id'] for a in filtered['sections'][1]['items']])
  self.assertTrue(any(item['id'] in n and 'Previously published startup' in n for n in notes))
 def test_unknown_sections_are_not_silently_accepted(self):
  e,_=self.fixture();e['sections'][0]['name']='Made up'
  with self.assertRaises(ValueError):normalize_sections(e)
 def test_quote_choices_are_exact_bounded_source_excerpts(self):
  from backend.schema import with_evidence
  e,s=self.fixture();schema=with_evidence(s)
  for source in s:
   for q in source['quote_candidates']:
    self.assertIn(q,source['text']);self.assertLessEqual(len(q.split()),25)
  self.assertEqual(schema['type'],'object')
 def test_quote_indices_resolve_only_to_their_own_source(self):
  from backend.schema import with_evidence,resolve_quotes
  e,s=self.fixture();with_evidence(s)
  for section in e['sections']:
   for a in section['items']:
    a['evidence_quotes']=[{'source_id':r,'quote_index':0} for r in a['source_ids']]
  resolve_quotes(e,s)
  self.assertIn(e['sections'][0]['items'][0]['evidence_quotes'][0]['quote'],next(x for x in s if x['id']==e['sections'][0]['items'][0]['source_ids'][0])['text'])
  e['sections'][0]['items'][0]['evidence_quotes'][0]['quote_index']=999
  with self.assertRaises(ValueError):resolve_quotes(e,s)
 def test_fixed_section_map_and_single_citation_representation(self):
  from backend.schema import with_evidence,resolve_quotes
  e,s=self.fixture();schema=with_evidence(s)
  e['sections']={section['name']:section['items'] for section in e['sections']}
  for articles in e['sections'].values():
   for a in articles:
    a['evidence_quotes']=[{'source_id':r,'quote_index':0} for r in a.pop('source_ids')]
  resolve_quotes(e,s)
  self.assertEqual(e['sections'][0]['name'],'World Today')
  a=e['sections'][0]['items'][0]
  self.assertEqual(a['source_ids'],[q['source_id'] for q in a['evidence_quotes']])
  self.assertEqual(len(schema['properties']['sections']['required']),7)
  self.assertEqual(schema['properties']['sections']['properties']['World Today']['items']['properties']['why_it_matters']['minLength'],1)
  self.assertNotIn('translation',schema['properties']['sections']['properties']['World Today']['items']['properties'])
  self.assertIn('translation',schema['properties']['sections']['properties']['English Vocabulary']['items']['properties'])
  self.assertEqual(schema['properties']['sections']['properties']['English Vocabulary']['minItems'],8)
  self.assertEqual(schema['properties']['sections']['properties']['English Vocabulary']['maxItems'],8)
 def test_citation_omission_is_rejected(self):
  from backend.schema import with_evidence,resolve_quotes
  e,s=self.fixture();with_evidence(s);e['sections'][0]['items'][0]['evidence_quotes']=[]
  with self.assertRaises(ValueError):resolve_quotes(e,s)
 def test_french_accents_decode_to_valid_database_text(self):
  from backend.schema import with_evidence,resolve_quotes,validate_storage_text
  e,s=self.fixture();with_evidence(s)
  for section in e['sections']:
   for a in section['items']:a['evidence_quotes']=[{'source_id':r,'quote_index':0} for r in a['source_ids']]
  e['sections'][5]['items'][0]['translation']='Conformit&eacute;'
  resolve_quotes(e,s);validate_storage_text(e)
  self.assertEqual(e['sections'][5]['items'][0]['translation'],'Conformité')
 def test_invalid_unicode_cannot_pass_storage_validation(self):
  from backend.schema import validate_storage_text
  for text in ['Conformit\x00e','bad\ud800','bad\ufffd']:
   with self.subTest(text=repr(text)):
    with self.assertRaises(ValueError):validate_storage_text({'translation':text})
  with self.assertRaises(ValueError):validate_storage_text({'bad\x00key':'value'})
 def test_direct_licensed_photo_survives_search_outage(self):
  from backend.retrieval import attach_photos
  a={'id':'pioneer-helmet','headline':'Pioneer Helmet','photo_query':'Pioneer Helmet','source_ids':['s']}
  edition={'sections':[{'name':'World Today','items':[{'id':'unpictured-'+str(i),'headline':'An unpictured report','photo_query':'No matching subject '+str(i),'source_ids':['s']} for i in range(5)]},{'name':'Two Facts of the Day','items':[a]}]}
  def get(url,**kwargs):
   if kwargs.get('method')=='HEAD':return b''
   if '/page/summary/Pioneer_Helmet' in url:return {'title':'Pioneer Helmet','originalimage':{'source':'https://upload.wikimedia.org/wikipedia/commons/b/b3/Pioneer_Helmet.jpg'}}
   if 'titles=' in url:return {'query':{'pages':{'1':{'title':'File:Pioneer Helmet.jpg','imageinfo':[{'mime':'image/jpeg','url':'https://upload.wikimedia.org/wikipedia/commons/b/b3/Pioneer_Helmet.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:Pioneer_Helmet.jpg','extmetadata':{'LicenseShortName':{'value':'CC BY 4.0'},'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'},'Artist':{'value':'Photographer'},'ImageDescription':{'value':'The Pioneer Helmet'}}}]}}}}
   return {'error':{'code':'cirrussearch-too-busy-error'}}
  attach_photos(edition,[{'id':'s','url':'https://example.org/reference'}],get,2)
  self.assertEqual(a['image']['license'],'CC BY 4.0')
  self.assertIn('Pioneer_Helmet.jpg',a['image']['url'])
 def test_bounded_correction_uses_the_full_audit_again(self):
  from backend import pipeline
  e,s=self.fixture();incomplete=copy.deepcopy(e);incomplete['sections'][0]['items'].pop()
  config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  gen=Mock(return_value=(copy.deepcopy(e),{}))
  audit=Mock(side_effect=[(incomplete,{}),(copy.deepcopy(e),{})])
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos',side_effect=self.complete_test_photos),patch.object(pipeline,'_model_call_count',2):
   result,_,_=run_pipeline(config,e['edition_date'],datetime(2026,12,23,tzinfo=ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},gen,audit)
  self.assertEqual(gen.call_count,1);self.assertEqual(audit.call_count,2);self.assertEqual(result['automation']['evidence_audit']['status'],'completed')
 def test_unavailable_audit_cannot_reach_photo_or_publication_stage(self):
  e,s=self.fixture();config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  def audit(*args):raise RuntimeError('Audit unavailable')
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos') as photos:
   with self.assertRaises(RuntimeError):run_pipeline(config,e['edition_date'],datetime(2026,12,23,tzinfo=ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},lambda *args:(copy.deepcopy(e),{}),audit)
   photos.assert_not_called()
 def test_newsletter_only_claims_are_discarded_before_publication(self):
  e,s=self.fixture();refs=e['sections'][0]['items'][0]['source_ids']
  for source in s:
   if source['id'] in refs:source['requires_corroboration']=True
  with self.assertRaisesRegex(ValueError,'corroboration'):quality(copy.deepcopy(e),s,e['edition_date'],dict(minimum_articles=5))
  filtered,notes=supported_draft(e,s,e['edition_date']);self.assertTrue(any('corroboration' in note for note in notes));self.assertLess(len(filtered['sections'][0]['items']),5)
 def test_safe_urls(self):
  self.assertFalse(safe_url('http://example.org'))
  self.assertFalse(safe_url('https://user:pass@example.org'))
  self.assertFalse(safe_url('https://evil.org/photo',('wikimedia.org',)))
  self.assertTrue(safe_url('https://upload.wikimedia.org/photo',('wikimedia.org',)))
 def test_html_instructions_are_not_markup(self):
  self.assertEqual(text_only('<script>secret()</script><p>A real fact</p><nav>ignore</nav>'),'A real fact')
 def test_two_independent_model_calls_and_photos(self):
  e,s=self.fixture();config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  config['publish_text_first']=False
  calls=[]
  def gen(*args):calls.append('generation');return copy.deepcopy(e),{'tokens':1}
  def audit(*args):calls.append('audit');return copy.deepcopy(e),{'tokens':1}
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos',side_effect=self.complete_test_photos):
   result,_,usage=run_pipeline(config,e['edition_date'],datetime(2026,12,23,tzinfo=ZoneInfo('Europe/Paris')),{},lambda *a,**k: {},gen,audit)
  self.assertEqual(calls,['generation','audit']);self.assertEqual(usage['calls'],2)
  self.assertGreaterEqual(usage['photos'],3)
 def test_photo_outage_cannot_publish_a_photo_free_edition(self):
  e,s=self.fixture();config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  config.update(publish_text_first=False,require_photo_minimum=True)
  def without_images(edition,*args,**kwargs):
   for section in edition['sections']:
    for article in section['items']:article.pop('image',None)
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos',side_effect=without_images):
   with self.assertRaisesRegex(ValueError,'Insufficient licensed subject photographs'):
    run_pipeline(config,e['edition_date'],datetime.now(ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},lambda *a:(copy.deepcopy(e),{}),lambda *a:(copy.deepcopy(e),{}))
 def test_text_first_publication_never_waits_for_an_image_provider(self):
  e,s=self.fixture();config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos',side_effect=RuntimeError('Image provider unavailable')) as photos:
   result,_,usage=run_pipeline(config,e['edition_date'],datetime.now(ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},lambda *a:(copy.deepcopy(e),{}),lambda *a:(copy.deepcopy(e),{}))
  photos.assert_not_called();self.assertEqual(usage['photos'],0);self.assertEqual(result['automation']['evidence_audit']['status'],'completed')
 def test_numeric_substrings_are_not_evidence(self):
  e,s=self.fixture()
  e['sections'][0]['items'][0]['summary']='There were 73 participants.'
  for source in s:
   if source['id'] in e['sections'][0]['items'][0]['source_ids']:source['text']='There were 173 participants.'
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_retrieved_headline_numbers_are_evidence(self):
  e,s=self.fixture();a=e['sections'][0]['items'][0]
  a['summary']='The source reports an impact extending through 2027.'
  for source in s:
   if source['id'] in a['source_ids']:source['title']='Impact will last through 2027'
  quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_quarter_abbreviations_preserve_supported_period(self):
  from backend.pipeline import numeric_tokens
  self.assertIn('1',numeric_tokens('The acquisition is expected in the first quarter of 2027.'))
  self.assertNotIn('2',numeric_tokens('The acquisition is expected in the first quarter of 2027.'))
 def test_spelled_small_quantities_are_not_new_figures(self):
  from backend.pipeline import numeric_tokens
  self.assertIn('6',numeric_tokens('Six healthcare professionals were sentenced.'))
  self.assertNotIn('7',numeric_tokens('Six healthcare professionals were sentenced.'))
 def test_ordinal_century_notation_is_equivalent(self):
  from backend.pipeline import numeric_tokens
  self.assertIn('7',numeric_tokens('An Anglo-Saxon helmet from the late seventh century.'))
  self.assertNotIn('8',numeric_tokens('An Anglo-Saxon helmet from the late seventh century.'))
 def test_year_only_dates_keep_precision_and_require_evidence(self):
  e,s=self.fixture();a=e['sections'][0]['items'][0];a['event_date']='2008'
  for source in s:
   if source['id'] in a['source_ids']:source['title']='A reference to events in 2008'
  quality(e,s,e['edition_date'],dict(minimum_articles=5))
  self.assertIsNone(a['event_date']);self.assertEqual(a['event_year'],2008)
  a['event_date']='1999'
  with self.assertRaises(ValueError):quality(e,s,e['edition_date'],dict(minimum_articles=5))
 def test_no_retry_on_quota_exhaustion(self):
  import urllib.error
  from backend import pipeline
  pipeline._model_call_count=0
  err=urllib.error.HTTPError('https://example.org',429,'quota',{},None)
  with patch('backend.pipeline.request',side_effect=err) as call:
   with self.assertRaises(urllib.error.HTTPError):pipeline.model_request('https://example.org',{}, {},dict(max_calls=3,max_retries=1))
   self.assertEqual(call.call_count,1)
  pipeline._model_call_count=0
 def test_transient_retry_respects_run_budget(self):
  import urllib.error
  from backend import pipeline
  pipeline._model_call_count=0
  err=urllib.error.HTTPError('https://example.org',503,'busy',{},None)
  with patch('backend.pipeline.request',side_effect=[err,{'ok':True},err]),patch('backend.pipeline.time.sleep'):
   self.assertTrue(pipeline.model_request('https://example.org',{}, {},dict(max_calls=3,max_retries=1)))
   with self.assertRaises(ValueError):pipeline.model_request('https://example.org',{}, {},dict(max_calls=3,max_retries=1))
  pipeline._model_call_count=0
 def test_source_failure_does_not_invent_content(self):
  with patch('backend.automation.collect_sources',return_value=[]):
   with self.assertRaises(ValueError):run_pipeline({'max_input_chars':100000},'2026-12-23',datetime.now(ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},lambda *a:None,lambda *a:None)
 def test_audit_failure_never_attaches_or_publishes(self):
  e,s=self.fixture();config=json.loads((ROOT/'backend/config.json').read_text());config['max_input_chars']=200000
  with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.attach_photos') as photos:
   with self.assertRaises(RuntimeError):run_pipeline(config,e['edition_date'],datetime.now(ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},lambda *a:(e,{}),lambda *a:(_ for _ in ()).throw(RuntimeError('quota exhausted')))
   photos.assert_not_called()
if __name__=='__main__':unittest.main()
