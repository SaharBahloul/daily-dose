import unittest
from datetime import datetime,timezone
from unittest.mock import Mock
from backend.publication_alerts import notify,PREFIX,MARKER

class AlertTests(unittest.TestCase):
    now=datetime(2026,12,24,6,17,tzinfo=timezone.utc)
    repo='SaharBahloul/daily-dose'
    def issue(self,state='open',test=False):
        return {'number':42,'title':PREFIX+'2026-12-24'+(' [TEST]' if test else ''),'state':state,'body':MARKER,'user':{'login':'github-actions[bot]'}}
    def test_missing_edition_creates_owner_mention_without_secrets(self):
        fetch=Mock(side_effect=[[],{'number':42}])
        self.assertEqual(notify(self.now,self.repo,'secret-token',False,fetch),'created')
        body=fetch.call_args.kwargs['data']['body']
        self.assertIn('@SaharBahloul',body);self.assertNotIn('secret-token',body)
        self.assertEqual(fetch.call_args.kwargs['method'],'POST')
    def test_repeated_failure_or_manually_closed_alert_does_not_spam(self):
        for state in ('open','closed'):
            fetch=Mock(return_value=[self.issue(state)])
            self.assertEqual(notify(self.now,self.repo,'token',False,fetch),'already_notified');fetch.assert_called_once()
    def test_success_without_an_incident_is_read_only(self):
        fetch=Mock(return_value=[])
        self.assertEqual(notify(self.now,self.repo,'token',True,fetch),'healthy');fetch.assert_called_once()
    def test_recovery_notifies_and_closes_only_its_own_issue(self):
        other=self.issue();other['user']={'login':'someone-else'}
        fetch=Mock(side_effect=[[other,self.issue()],{},{}])
        self.assertEqual(notify(self.now,self.repo,'token',True,fetch),'recovered')
        self.assertEqual(fetch.call_count,3)
        self.assertIn('@SaharBahloul',fetch.call_args_list[1].kwargs['data']['body'])
        self.assertEqual(fetch.call_args.kwargs['data']['state'],'closed')
    def test_test_notification_is_distinct_from_real_incident(self):
        fetch=Mock(side_effect=[[self.issue()],{}])
        notify(self.now,self.repo,'token',False,fetch,test=True)
        self.assertTrue(fetch.call_args.kwargs['data']['title'].endswith('[TEST]'))
        self.assertIn('No outage occurred',fetch.call_args.kwargs['data']['body'])
    def test_no_late_alert_is_sent_before_morning_deadline(self):
        import os
        from unittest.mock import patch
        from backend.publication_alerts import main
        clock=Mock();clock.now.return_value=datetime(2026,12,25,5,49,tzinfo=timezone.utc)
        with patch('sys.argv',['alerts']),patch.dict(os.environ,{'GITHUB_REPOSITORY':self.repo,'GH_TOKEN':'test'}),patch('backend.publication_alerts.datetime',clock),patch('backend.publication_alerts.notify') as alert:
            main();alert.assert_not_called()
    def test_paris_day_is_used_across_utc_midnight(self):
        fetch=Mock(side_effect=[[],{}])
        notify(datetime(2026,12,23,23,17,tzinfo=timezone.utc),self.repo,'token',False,fetch)
        self.assertIn('2026-12-24',fetch.call_args.kwargs['data']['title'])
if __name__=='__main__':unittest.main()
