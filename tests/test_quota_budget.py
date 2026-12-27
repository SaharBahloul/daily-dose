"""AI attempts are frequent early, sparse later and zero after success."""
import unittest,uuid
from datetime import datetime,timedelta
from unittest.mock import Mock
from backend.retries import RetryDeferred,attempt_spacing,recover_retry_slot
from backend.schedule_gate import PARIS

class QuotaBudgetTests(unittest.TestCase):
    def test_spacing_grows_through_the_paris_day_in_both_seasons(self):
        for month in (1,7):
            at=lambda hour:attempt_spacing(datetime(2026,month,15,hour,23,tzinfo=PARIS))
            self.assertEqual([at(h) for h in (6,8,9,11,12,23)],[28,28,60,60,180,180])
    def test_a_day_that_never_succeeds_stays_far_below_the_daily_request_quota(self):
        now=datetime(2026,12,28,5,11,tzinfo=PARIS);last=None;attempts=0
        while now.day==28:
            if last is None or (now-last).total_seconds()>=attempt_spacing(now)*60:attempts+=1;last=now
            now+=timedelta(minutes=5)
        self.assertLessEqual(attempts*4,80)
    def test_quota_error_pauses_for_three_hours_but_other_errors_do_not(self):
        now=datetime(2026,12,28,7,tzinfo=PARIS);db=Mock(url='https://example.org/rest/v1/',headers={})
        def row(error):return {'token':str(uuid.uuid4()),'status':'failed','error':error,'started_at':(now-timedelta(minutes=30)).isoformat()}
        with self.assertRaises(RetryDeferred):recover_retry_slot(db,'2026-12-28',now,Mock(return_value=[row('HTTPError: HTTP 429')]),min_retry_minutes=28)
        for error in (None,'ValueError: Incomplete required sections'):
            self.assertTrue(recover_retry_slot(db,'2026-12-28',now,Mock(side_effect=[[row(error)],[{}]]),min_retry_minutes=28))
if __name__=='__main__':unittest.main()
