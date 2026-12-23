import unittest,uuid
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock,patch
from backend.retries import recover_retry_slot,LEASE_MINUTES

class RetryTests(unittest.TestCase):
 def setUp(self):
  self.now=datetime(2026,12,24,7,tzinfo=timezone.utc);self.day='2026-12-24'
  self.db=Mock(url='https://example.org/rest/v1/',headers={'apikey':'test-only'})
  self.token=str(uuid.uuid4())
 def row(self,status,minutes=0):
  return {'token':self.token,'status':status,'started_at':(self.now-timedelta(minutes=minutes)).isoformat()}
 def test_failed_attempt_can_be_reclaimed_with_compare_and_delete(self):
  req=Mock(side_effect=[[self.row('failed')],[{'token':self.token}]])
  self.assertTrue(recover_retry_slot(self.db,self.day,self.now,req))
  args,kw=req.call_args
  self.assertIn('token=eq.'+self.token,args[0]);self.assertIn('status=eq.failed',args[0]);self.assertEqual(kw['method'],'DELETE')
  self.assertEqual(kw['headers']['Prefer'],'return=representation')
 def test_runner_termination_leaves_an_expired_reservation_that_can_recover(self):
  req=Mock(side_effect=[[self.row('running',LEASE_MINUTES+1)],[{'token':self.token}]])
  self.assertTrue(recover_retry_slot(self.db,self.day,self.now,req));self.assertIn('started_at=lt.',req.call_args.args[0])
  self.assertIn('status=eq.running',req.call_args.args[0])
 def test_active_future_or_naive_reservation_is_never_cleared(self):
  for minutes in [0,LEASE_MINUTES,LEASE_MINUTES-1,-10]:
   req=Mock(return_value=[self.row('running',minutes)])
   self.assertFalse(recover_retry_slot(self.db,self.day,self.now,req));req.assert_called_once()
  row=self.row('running',30);row['started_at']='2026-12-24T06:00:00'
  req=Mock(return_value=[row]);self.assertFalse(recover_retry_slot(self.db,self.day,self.now,req));req.assert_called_once()
 def test_empty_and_saved_draft_slots_are_not_deleted(self):
  for rows in [[],[self.row('draft')]]:
   req=Mock(return_value=rows);self.assertFalse(recover_retry_slot(self.db,self.day,self.now,req));req.assert_called_once()
 def test_newer_token_winning_race_is_not_reported_as_recovered(self):
  req=Mock(side_effect=[[self.row('failed')],[]]);self.assertFalse(recover_retry_slot(self.db,self.day,self.now,req))
  self.assertIn('token=eq.'+self.token,req.call_args.args[0])
 def test_already_published_day_makes_no_ai_calls_or_reservation_changes(self):
  from backend.automation import main,PARIS
  today=datetime.now(PARIS).date().isoformat()
  row={'edition_date':today,'published_at':datetime.now(timezone.utc).isoformat(),'payload':{'sections':[],'sources':[]}}
  with patch('sys.argv',['automation','--retry-failed']),patch('backend.pipeline.Database') as db,patch('backend.pipeline.request',return_value=[row]) as req,patch('backend.pipeline.generate') as generate,patch('backend.automation.run_pipeline') as pipeline:
   main();generate.assert_not_called();pipeline.assert_not_called();db.return_value.rpc.assert_not_called();req.assert_called_once()
 def test_retry_does_not_publish_when_content_validation_fails(self):
  from backend.automation import main
  with patch('sys.argv',['automation','--retry-failed']),patch('backend.pipeline.Database') as db,patch('backend.pipeline.request',return_value=[]),patch('backend.retries.recover_retry_slot') as recover,patch('backend.automation.run_pipeline',side_effect=ValueError('Unsupported claims')):
   with self.assertRaises(SystemExit) as error:main()
   self.assertEqual(error.exception.code,1);recover.assert_called_once()
   self.assertEqual([c.args[0] for c in db.return_value.rpc.call_args_list],['claim_generation','fail_generation'])

if __name__=='__main__':unittest.main()
