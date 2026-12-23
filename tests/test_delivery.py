import copy,json,socket,tempfile,unittest,urllib.request
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock,patch
from backend.network import public_url,check_destination,SafeRedirects
from backend.discovery import page_evidence,hugo_leads
from backend.export_public import build_snapshots,public_edition
from backend.freshness import photo_id,canonical_url
from backend.retrieval import licensed_photo
from backend.verify_run import validate_run

ROOT=Path(__file__).resolve().parents[1]

class DeliveryTests(unittest.TestCase):
 def fixture(self):
  r=json.loads((ROOT/'backend/global-edition-review.json').read_text())
  return {'status':'published','edition_date':r['edition']['edition_date'],'published_at':'2026-12-23T07:00:00+00:00','payload':{**r['edition'],'sources':r['evidence']}}
 def test_nonpublic_destinations_and_credentials_are_blocked(self):
  for url in ['http://example.org','https://localhost/x','https://127.0.0.1','https://10.0.0.1','https://[::1]','https://169.254.169.254/','https://user:pass@example.org','https://example.org:444/','https://example.org/\nsecret']:
   with self.subTest(url=url):self.assertFalse(public_url(url))
  self.assertTrue(public_url('https://example.org/article'))
 def test_dns_and_secret_redirect_checks(self):
  with patch('backend.network.socket.getaddrinfo',return_value=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('127.0.0.1',443))]):
   with self.assertRaises(ValueError):check_destination('https://example.org')
  req=urllib.request.Request('https://example.org',headers={'apikey':'test-only'})
  with patch('backend.network.check_destination'):
   with self.assertRaises(ValueError):SafeRedirects().redirect_request(req,None,302,'redirect',{},'https://other.example.org')
 def test_private_fields_and_drafts_never_enter_cdn_export(self):
  row=self.fixture();row['payload']['private_token']='DO_NOT_EXPORT';row['payload']['sections'][0]['items'][0]['internal_notes']='DO_NOT_EXPORT';row['payload']['sources'][0]['text']='DO_NOT_EXPORT'
  public=public_edition(row)
  self.assertNotIn('DO_NOT_EXPORT',json.dumps(public));self.assertNotIn('evidence_quotes',json.dumps(public))
  row['status']='draft'
  with self.assertRaises(ValueError):public_edition(row)
 def test_cdn_export_is_idempotent_and_keeps_previous_immutable_version(self):
  row=self.fixture()
  with tempfile.TemporaryDirectory() as folder:
   first=build_snapshots([row],[],folder);same=build_snapshots([row],[],folder)
   self.assertEqual(first,same)
   old=first['latest']['path'].removeprefix('/data/')
   row['payload']['sections'][0]['items'][0]['headline']='A corrected sourced headline'
   row['published_at']='2026-12-23T08:00:00+00:00'
   second=build_snapshots([row],[],folder)
   self.assertNotEqual(first['latest']['path'],second['latest']['path']);self.assertTrue((Path(folder)/old).exists())
   history=json.loads((Path(folder)/'history.json').read_text());self.assertTrue(history['all_term_keys']);self.assertTrue(history['all_fact_urls'])
 def test_search_index_time_is_not_used_as_publication_time(self):
  page=b'<html><meta name="description" content="A factual report with sufficient public context. '+b'More original reporting. '*12+b'"></html>'
  get=lambda url,**kw:b'User-agent: *\nAllow: /' if url.endswith('robots.txt') else page
  now=datetime(2026,12,23,tzinfo=timezone.utc)
  self.assertIsNone(page_evidence('https://example.org/story','world',now,get,['example.org'],{},'test'))
  fact=page_evidence('https://example.org/story','fact',now,get,['example.org'],{},'test')
  self.assertEqual(fact['date_kind'],'reference_checked')
 def test_paywall_and_robots_disallow_are_respected(self):
  blocked=Mock(return_value=b'User-agent: *\nDisallow: /')
  self.assertIsNone(page_evidence('https://example.org/story','fact',datetime.now(timezone.utc),blocked,['example.org'],{},'test'));self.assertEqual(blocked.call_count,1)
  page=b'<script type="application/ld+json">{"@type":"NewsArticle","isAccessibleForFree":false,"articleBody":"'+b'A long public-looking excerpt. '*12+b'"}</script>'
  get=lambda url,**kw:b'User-agent: *\nAllow: /' if url.endswith('robots.txt') else page
  self.assertIsNone(page_evidence('https://example.org/story','fact',datetime.now(timezone.utc),get,['example.org'],{},'test'))
 def test_thumbnail_sizes_do_not_evade_photo_repetition_checks(self):
  a={'url':'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Subject.jpg/1000px-Subject.jpg'}
  b={'url':'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Subject.jpg/500px-Subject.jpg?utm_source=test'}
  c={'source_url':'https://commons.wikimedia.org/wiki/File:Subject.jpg'}
  self.assertEqual(photo_id(a),photo_id(b));self.assertEqual(photo_id(b),photo_id(c))
  self.assertNotEqual(canonical_url('https://example.org/article?id=1'),canonical_url('https://example.org/article?id=2'))
 def test_recent_photo_is_rejected_before_download(self):
  page={'title':'File:Subject.jpg','imageinfo':[{'mime':'image/jpeg','url':'https://upload.wikimedia.org/wikipedia/commons/a/ab/Subject.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:Subject.jpg','extmetadata':{'Artist':{'value':'Photographer'},'LicenseShortName':{'value':'CC BY 4.0'},'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'}}}]}
  get=Mock();self.assertIsNone(licensed_photo(page,'Subject',get,{'commons:subject.jpg'}));get.assert_not_called()
 def test_named_subject_and_country_mismatches_are_rejected(self):
  get=Mock()
  for title,query in [('File:BentyGrangeHelmSide.jpg','Pioneer Helmet'),('File:South_sudan_refugees.jpg','Sudan displacement')]:
   page={'title':title,'imageinfo':[{'mime':'image/jpeg','extmetadata':{}}]}
   self.assertIsNone(licensed_photo(page,query,get))
  get.assert_not_called()
 def test_search_rank_cannot_substitute_an_unrelated_ted_portrait_for_a_truck(self):
  page={'title':'File:Elon Musk and Chris Anderson at TED 2017.jpg','imageinfo':[{'mime':'image/jpeg','extmetadata':{'ImageDescription':{'value':'An interview that mentions electric autonomous freight trucks.'}}}]}
  get=Mock();self.assertIsNone(licensed_photo(page,'Electric autonomous freight truck',get));get.assert_not_called()
 def test_a_politician_hearing_is_not_a_generic_photo_of_a_country_parliament(self):
  page={'title':'File:Hearing of Janez Lenarcic (Slovenia).jpg','imageinfo':[{'mime':'image/jpeg','extmetadata':{'ImageDescription':{'value':'Slovenia European Parliament hearing'}}}]}
  self.assertIsNone(licensed_photo(page,'Slovenia parliament',Mock()))
 def test_openverse_commons_numeric_landing_pages_resolve_checked_photos(self):
  from backend.retrieval import openverse_photo
  index={'results':[{'foreign_landing_url':'https://commons.wikimedia.org/w/index.php?curid=61883272'}]}
  page={'title':'File:Einride T-pod.jpg','imageinfo':[{'mime':'image/jpeg','url':'https://upload.wikimedia.org/wikipedia/commons/a/ab/Einride.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:Einride_T-pod.jpg','extmetadata':{'Artist':{'value':'Photographer'},'LicenseShortName':{'value':'CC BY 4.0'},'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'}}}]}
  get=Mock(side_effect=[index,{'query':{'pages':{'61883272':page}}},b''])
  photo=openverse_photo('Einride',get,set())
  self.assertEqual(photo['credit'],'Photographer');self.assertIn('pageids=61883272',get.call_args_list[1].args[0])
 def test_photo_review_is_bound_to_exact_validated_text(self):
  from backend.media_review import apply_review,body_digest
  edition=self.fixture()['payload'];edition['edition_date']='2026-12-23'
  first=edition['sections'][0]['items'][0]
  photo={'url':'https://upload.wikimedia.org/wikipedia/commons/a/ab/Subject.jpg','source_url':'https://commons.wikimedia.org/wiki/File:Subject.jpg','credit':'Photographer','caption':'The relevant subject, context view.','license':'CC BY 4.0'}
  review={'edition_date':edition['edition_date'],'body_digest':body_digest(edition),'photos':{first['id']:photo}}
  result=apply_review(edition,review,Mock(),set())
  self.assertEqual(body_digest(result),body_digest(edition));self.assertEqual(result['sections'][0]['items'][0]['image'],photo)
  bad=copy.deepcopy(edition);bad['sections'][0]['items'][0]['summary']='Changed claim'
  with self.assertRaises(ValueError):apply_review(bad,review,Mock(),set())
  with self.assertRaises(ValueError):apply_review(edition,review,Mock(),{photo_id(photo)})
 def test_artifacts_from_pull_requests_or_other_repositories_cannot_publish(self):
  run={'head_repository':{'full_name':'owner/app'},'head_branch':'main','status':'completed','conclusion':'success','path':'.github/workflows/daily-edition.yml','event':'workflow_dispatch'}
  validate_run(run,'owner/app')
  for key,value in [('head_branch','attacker'),('conclusion','failure'),('event','pull_request')]:
   bad={**run,key:value}
   with self.assertRaises(ValueError):validate_run(bad,'owner/app')
  with self.assertRaises(ValueError):validate_run(run,'different/repo')

if __name__=='__main__':unittest.main()
