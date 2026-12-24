import copy,json,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock
from backend.schedule_gate import primary_due,watchdog_due,prepare_due
from backend.freshness_watchdog import live_today,recover

class ScheduleTests(unittest.TestCase):
    def test_preparation_is_before_the_public_reading_deadline_in_both_seasons(self):
        for clock in ('2026-12-24T05:00','2026-12-24T05:30','2026-07-01T04:00','2026-07-01T04:30'):self.assertTrue(prepare_due(self.time(clock)))
        for clock in ('2026-12-24T04:30','2026-07-01T05:00'):self.assertFalse(prepare_due(self.time(clock)))
    def time(self,value):return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    def test_winter_and_summer_ticks_follow_paris_without_an_early_edition(self):
        for prefix,hours in [('2026-12-24T',('06:00','06:30','07:00','08:00')),('2026-07-01T',('05:00','05:30','06:00','07:00'))]:
            for hour in hours:self.assertTrue(primary_due(self.time(prefix+hour)))
        for clock in ('2026-12-24T05:30','2026-07-01T06:30','2026-07-01T22:00'):
            self.assertFalse(primary_due(self.time(clock)))
    def test_watchdog_checks_hourly_until_the_end_of_the_paris_day(self):
        for clock in ('2026-12-24T06:17','2026-12-24T08:17','2026-07-01T05:17','2026-07-01T07:17'):self.assertTrue(watchdog_due(self.time(clock)))
        for clock in ('2026-12-24T05:17','2026-12-24T23:17','2026-07-01T22:17'):self.assertFalse(watchdog_due(self.time(clock)))
    def test_late_retries_continue_through_23_paris_and_stop_at_midnight(self):
        for clock in ('2026-12-24T09:00','2026-12-24T22:00','2026-07-01T08:00','2026-07-01T21:00'):
            self.assertTrue(primary_due(self.time(clock)))
        for clock in ('2026-12-24T22:17','2026-07-01T21:17'):
            self.assertTrue(watchdog_due(self.time(clock)))
        for clock in ('2026-12-24T23:00','2026-07-01T22:00'):
            self.assertFalse(primary_due(self.time(clock)))
    def test_stale_site_dispatches_existing_guarded_pipeline_once(self):
        fetch=Mock(side_effect=[{'latest':{'edition_date':'2026-12-23'}},{'workflow_runs':[]},b''])
        self.assertEqual(recover(self.time('2026-12-24T08:17'),'SaharBahloul/daily-dose','test-token',fetch),'recovery_dispatched')
        call=fetch.call_args_list[-1]
        self.assertEqual(call.kwargs['data'],{'ref':'main','inputs':{'retry_failed':'true'}});self.assertEqual(call.kwargs['method'],'POST')
    def test_watchdog_does_not_duplicate_an_active_generation(self):
        fetch=Mock(side_effect=[{'latest':{}},{'workflow_runs':[{'status':'in_progress'}]}])
        self.assertEqual(recover(self.time('2026-12-24T08:17'),'SaharBahloul/daily-dose','test-token',fetch),'already_running');self.assertEqual(fetch.call_count,2)
    def test_a_current_index_alone_is_not_proof_of_public_delivery(self):
        fetch=Mock(side_effect=[{'latest':{'edition_date':'2026-12-24','published_at':'2026-12-24T06:10:00+00:00','path':'/data/editions/current.json'}},OSError('Not deployed')])
        self.assertFalse(live_today(self.time('2026-12-24T08:17'),fetch))
    def test_a_complete_live_today_edition_needs_no_dispatch_or_ai(self):
        root=Path(__file__).resolve().parents[1]/'frontend/public'
        latest=json.loads((root/'data/index.json').read_text())['latest']
        row=json.loads((root/latest['path'].lstrip('/')).read_text())
        row.update(edition_date='2026-12-24',published_at='2026-12-24T06:10:00+00:00')
        latest.update(edition_date=row['edition_date'],published_at=row['published_at'])
        fetch=Mock(side_effect=[{'latest':latest},row])
        self.assertEqual(recover(self.time('2026-12-24T08:17'),'SaharBahloul/daily-dose','test-token',fetch),'fresh')
        self.assertEqual(fetch.call_count,2)
    def test_paris_dst_change_weekends_keep_seven_am(self):
        for clock in ('2026-03-28T06:00','2026-03-29T05:00','2026-10-24T05:00','2026-10-25T06:00'):self.assertTrue(primary_due(self.time(clock)))
if __name__=='__main__':unittest.main()
