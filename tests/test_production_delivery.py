import unittest
from unittest.mock import Mock
from backend.verify_delivery import delivered,redeploy_needed

class ProductionDeliveryTests(unittest.TestCase):
 def setUp(self):self.expected={'edition_date':'2026-12-23','published_at':'2026-12-23T07:01:00Z','path':'/data/editions/2026-12-23.hash.json'}
 def ready(self):return Mock(side_effect=[{'latest':self.expected},{'edition_date':self.expected['edition_date'],'published_at':self.expected['published_at'],'payload':{'sections':[]}}])
 def test_both_production_index_and_edition_must_match(self):
  fetch=self.ready();self.assertTrue(delivered(self.expected,fetch))
  self.assertTrue(all(c.kwargs['headers']['User-Agent'].startswith('DailyDose/1.0') for c in fetch.call_args_list))
  stale={**self.expected,'published_at':'2026-12-22T07:01:00Z'}
  self.assertFalse(delivered(self.expected,Mock(return_value={'latest':stale})))
  missing=Mock(side_effect=[{'latest':self.expected},b'<html>SPA fallback</html>'])
  self.assertFalse(delivered(self.expected,missing))
 def test_same_timestamp_with_different_content_is_not_accepted(self):
  self.assertFalse(delivered(self.expected,self.ready(),content={'different':'edition'}))
 def test_wrong_edition_body_is_not_a_successful_deployment(self):
  fetch=Mock(side_effect=[{'latest':self.expected},{'edition_date':'2026-12-22','published_at':self.expected['published_at'],'payload':{'sections':[]}}])
  self.assertFalse(delivered(self.expected,fetch))
 def test_pending_build_is_not_duplicated_and_delivered_content_never_redeploys(self):
  self.assertFalse(redeploy_needed(self.expected,[],self.ready()))
  self.assertFalse(redeploy_needed(self.expected,[{'name':'Cloudflare Pages','status':'in_progress'}],Mock(side_effect=RuntimeError())))
 def test_failed_build_can_retry_without_any_model_call(self):
  self.assertTrue(redeploy_needed(self.expected,[{'name':'Cloudflare Pages','status':'completed','conclusion':'failure'}],Mock(side_effect=RuntimeError())))
 def test_malformed_remote_paths_are_never_followed(self):
  expected={**self.expected,'path':'https://attacker.example/edition.json'};fetch=Mock(return_value={'latest':expected})
  self.assertFalse(delivered(expected,fetch));fetch.assert_called_once()
if __name__=='__main__':unittest.main()
