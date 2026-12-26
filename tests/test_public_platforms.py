import copy,json,unittest,urllib.parse
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock,patch
from backend.public_platforms import social_reference,referenced_posts,corroboration_error
from backend.retrieval import collect_sources
from backend.discovery import research,page_evidence
from backend.export_public import public_source
from backend.automation import budget

class PublicPlatformTests(unittest.TestCase):
 def test_only_public_post_permalinks_are_recognized(self):
  x=social_reference('https://twitter.com/Example/status/1234567890123456789?utm_source=news')
  self.assertEqual(x['url'],'https://x.com/Example/status/1234567890123456789');self.assertEqual(x['access'],'referenced_by_publisher_not_fetched')
  self.assertEqual(social_reference('https://www.linkedin.com/posts/example-announcement-activity-1234567890123456789-abc')['platform'],'LinkedIn')
  for url in ['https://linkedin.com/posts/..','https://linkedin.com/posts/%2e%2e','https://linkedin.com/in/person','https://x.com/Example','https://twitter.com/intent/tweet','https://linkedin.com.evil.example/posts/test','https://user:pass@linkedin.com/posts/test','javascript:alert(1)']:
   self.assertIsNone(social_reference(url))
 def test_references_are_bounded_and_do_not_fetch_anything(self):
  html=''.join(f'<a href="https://x.com/Example/status/{1234567890123456789+i}">Public post</a>' for i in range(10))
  self.assertEqual(len(referenced_posts(html)),6)
 def feed(self,content,author='Writer',url='https://newsletter.example/p/story'):
  return ('<rss xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item><title>A public newsletter</title><link>'+url+'</link><pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate><dc:creator>'+author+'</dc:creator><content:encoded><![CDATA['+content+']]></content:encoded></item></channel></rss>').encode()
 def config(self):return {'sources':[{'url':'https://newsletter.example/feed','publisher':'Newsletter','approved':True,'permission_note':'Public RSS excerpts only','adapter':'substack_public_rss','require_author':True,'kind':'analysis','fetch_article':True}]}
 def test_public_newsletter_is_an_excerpt_requiring_corroboration(self):
  get=Mock(return_value=self.feed('A public educational paragraph. '*200));rows=collect_sources(self.config(),datetime(2026,12,23,12,tzinfo=timezone.utc),get)
  self.assertEqual(len(rows),1);self.assertEqual(rows[0]['source_scope'],'public_rss_excerpt');self.assertTrue(rows[0]['requires_corroboration']);self.assertLessEqual(len(rows[0]['text']),1800);get.assert_called_once()
 def test_paywall_missing_author_and_offsite_items_are_skipped(self):
  for data in [self.feed('This post is for paid subscribers. '+'Paid preview. '*30),self.feed('Public text. '*30,author=''),self.feed('Public text. '*30,url='https://elsewhere.example/p/story'),self.feed('Public text. '*30,url='https://newsletter.example/p/story?token=private')]:
   get=Mock(return_value=data);self.assertEqual(collect_sources(self.config(),datetime(2026,12,23,12,tzinfo=timezone.utc),get),[]);get.assert_called_once()
 def test_same_publisher_and_another_weak_source_are_not_corroboration(self):
  sources={'a':{'url':'https://newsletter.example/a','publisher_group':'owner','requires_corroboration':True},'b':{'url':'https://mirror.example/b','publisher_group':'owner'},'c':{'url':'https://other.example/c','requires_corroboration':True},'d':{'url':'https://official.example/report','primary':True}}
  for ids in [['a'],['a','b'],['a','c']]:self.assertTrue(corroboration_error({'source_ids':ids},sources))
  self.assertIsNone(corroboration_error({'source_ids':['a','d']},sources))
 def test_public_export_keeps_links_but_drops_untrusted_post_text(self):
  source={'id':'s','publisher':'Reporter','url':'https://example.org','platform_references':[{'url':'https://x.com/Example/status/1234567890123456789','post_text':'PRIVATE_OR_UNLICENSED','access':'verified'}]}
  result=public_source(source);self.assertNotIn('PRIVATE_OR_UNLICENSED',json.dumps(result));self.assertEqual(result['platform_references'][0]['access'],'referenced_by_publisher_not_fetched')
 def test_social_search_leads_are_not_scraped(self):
  queries=[{'query':'world events','kind':'world'},{'query':'startup funding','kind':'startup'},{'query':'historical fact','kind':'fact'}]
  config={'discovery':{'allowed_hosts':['news.example'],'max_queries':5,'max_pages':3,'public_platform_queries':[{'query':'LinkedIn funding','kind':'startup'},{'query':'Twitter announcement','kind':'world'}]}}
  get=Mock(return_value={'articles':[{'url':'https://www.linkedin.com/posts/public-announcement-1234567890123456789'}]})
  with patch('backend.discovery.plan_queries',return_value=(queries,{})),patch('backend.discovery.hugo_leads',return_value=[]),patch('backend.discovery.time.sleep'):
   rows,usage=research([],datetime.now(timezone.utc),{},config,get,Mock())
  self.assertEqual(rows,[]);self.assertEqual(usage['search_requests'],5);self.assertTrue(all('api.gdeltproject.org' in c.args[0] for c in get.call_args_list))
 def test_public_search_rate_limit_stops_further_requests(self):
  import urllib.error
  config={'discovery':{'allowed_hosts':['news.example'],'max_queries':5,'public_platform_queries':[{'query':'LinkedIn funding','kind':'startup','platform':'LinkedIn'}]}}
  get=Mock(side_effect=urllib.error.HTTPError('https://api.gdeltproject.org',429,'quota',{},None))
  with patch('backend.discovery.plan_queries',return_value=([{'query':'world events','kind':'world'}],{})),patch('backend.discovery.hugo_leads',return_value=[]):
   _,usage=research([],datetime.now(timezone.utc),{},config,get,Mock())
  get.assert_called_once();self.assertEqual(usage['search_requests'],1);self.assertEqual(usage['queries'][0]['error'],429)
 def test_only_posts_inside_the_retrieved_article_are_attached(self):
  html=b'<html><nav><a href="https://x.com/Other/status/1234567890123456789">Elsewhere</a></nav><meta property="article:published_time" content="2026-12-23T10:00:00Z"><article><p>'+b'A public factual report. '*20+b'</p><a href="https://www.linkedin.com/posts/example-announcement-1234567890123456789">Announcement</a></article></html>'
  get=lambda url,**kw:b'User-agent: *\nAllow: /' if url.endswith('robots.txt') else html
  row=page_evidence('https://news.example/story','startup',datetime(2026,12,23,12,tzinfo=timezone.utc),get,['news.example'],{},'test')
  self.assertEqual([r['platform'] for r in row['platform_references']],['LinkedIn'])
 def test_publish_eligibility_requires_completed_current_source_audit(self):
  from backend.automation import completed_audit
  for payload in [{},{'automation':{'status':'validated'}},{'automation':{'evidence_audit':{'status':'failed','source_policy':'public-platforms-v1'}}}]:self.assertFalse(completed_audit(payload))
  self.assertTrue(completed_audit({'automation':{'evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}}}))
 def test_ai_scope_review_cannot_claim_unread_post_verification(self):
  from backend.verify_public_sources import check_review
  sources=[{'id':'newsletter','requires_corroboration':True}]
  good={'source_id':'newsletter','requires_corroboration':True,'linkedin_or_x_post_body_verified':False,'reason':'Attributed commentary requires separately retrieved supporting evidence.'}
  self.assertEqual(len(check_review({'reviews':[good]},sources)),1)
  for bad in [{**good,'requires_corroboration':False},{**good,'linkedin_or_x_post_body_verified':True},{**good,'source_id':'invented'}]:
   with self.assertRaises(ValueError):check_review({'reviews':[bad]},sources)
 def test_newsletter_links_follow_only_allowed_public_reference_hosts(self):
  from backend.public_platforms import public_reference_links
  html='<a href="https://arxiv.org/abs/1234.56789">Study</a><a href="https://x.com/Example/status/1234567890123456789">Post</a><a href="https://official.example/report?token=private">Private</a>'
  self.assertEqual(public_reference_links(html,['arxiv.org','x.com','official.example']),['https://arxiv.org/abs/1234.56789'])
 def test_old_reference_remains_background_and_cannot_be_current_news(self):
  html=b'<html><title>A public study</title><meta property="article:published_time" content="2019-01-01T10:00:00Z"><main>'+b'A published research finding with context. '*20+b'</main></html>'
  get=lambda url,**kw:b'User-agent: *\nAllow: /' if url.endswith('robots.txt') else html
  now=datetime(2026,12,23,12,tzinfo=timezone.utc)
  row=page_evidence('https://official.example/report','reference',now,get,['official.example'],{},'Newsletter cited reference')
  self.assertEqual(row['kind'],'reference');self.assertTrue(row['published_at'].startswith('2019'));self.assertEqual(row['date_kind'],'published')
  self.assertIsNone(page_evidence('https://official.example/report','world',now,get,['official.example'],{},'test'))
 def test_challenge_page_is_not_reference_evidence(self):
  html=b'<html><title>Client Challenge</title><meta name="description" content="'+b'Please authenticate to continue. '*20+b'"></html>'
  get=lambda url,**kw:b'User-agent: *\nAllow: /' if url.endswith('robots.txt') else html
  self.assertIsNone(page_evidence('https://official.example/report','reference',datetime.now(timezone.utc),get,['official.example'],{},'test'))
 def test_newsletters_do_not_crowd_out_minimum_reporting_budget(self):
  evidence=[{'id':'weak'+str(i),'kind':'analysis','text':'Newsletter commentary. '*1000} for i in range(8)]
  evidence += [{'id':'world'+str(i),'kind':'world','allowed_current_news':True,'text':'A dated news report. '*15} for i in range(5)]
  evidence += [{'id':'startup'+str(i),'kind':'startup','allowed_startup_report':True,'text':'An official startup announcement. '*15} for i in range(4)]
  root=Path(__file__).resolve().parents[1];limit=72000+len((root/'backend/prompt.txt').read_text())+14000
  selected=budget(evidence,{},dict(max_input_chars=limit));self.assertGreaterEqual(sum(s['kind']=='world' for s in selected),5);self.assertGreaterEqual(sum(s['kind']=='startup' for s in selected),4)

class OptionalPlannerOutageTests(unittest.TestCase):
 def test_optional_timeout_keeps_source_research_without_skipping_mandatory_checks(self):
  from backend.discovery import research
  from unittest.mock import patch,Mock
  from datetime import datetime,timezone
  config={'discovery':{'allowed_hosts':['example.org'],'max_queries':1,'max_pages':1,'public_platform_queries':[{'query':'startup funding','kind':'startup'}]}}
  fetch=Mock(return_value={'articles':[]})
  with patch('backend.discovery.plan_queries',side_effect=TimeoutError()) as planner,patch('backend.discovery.hugo_leads',return_value=[]):
   rows,usage=research([],datetime.now(timezone.utc),{},config,fetch,Mock())
  self.assertEqual(rows,[]);self.assertEqual(planner.call_args.args[2]['request_timeout_seconds'],45)
  self.assertEqual(planner.call_args.args[2]['max_retries'],0);fetch.assert_called_once()
 def test_quota_exhaustion_is_not_ignored_for_additional_ai_requests(self):
  import urllib.error
  from backend.discovery import research
  from unittest.mock import patch,Mock
  from datetime import datetime,timezone
  error=urllib.error.HTTPError('https://example.org',429,'quota',{},None)
  with patch('backend.discovery.plan_queries',side_effect=error):
   with self.assertRaises(urllib.error.HTTPError):research([],datetime.now(timezone.utc),{}, {'discovery':{}},Mock(),Mock())
if __name__=='__main__':unittest.main()
