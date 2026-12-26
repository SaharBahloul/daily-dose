import copy,json,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import Mock
from backend.schedule_gate import primary_due,watchdog_due,prepare_due
from backend.freshness_watchdog import live_today,recover

class ScheduleTests(unittest.TestCase):
    def time(self,value):return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
    def test_start_times_in_both_seasons_and_delayed_preparation(self):
        for clock in ('2026-12-25T04:11','2026-07-01T03:11','2026-12-25T11:27','2026-07-01T20:59'):
            self.assertTrue(prepare_due(self.time(clock)))
        for clock in ('2026-12-25T03:59','2026-07-01T02:59'):
            self.assertFalse(prepare_due(self.time(clock)))
    def test_delayed_ticks_have_no_minute_gaps_and_follow_paris_day(self):
        for day,offset in [('2026-12-25',1),('2026-07-01',2)]:
            for hour in range(6,24):
                for minute in (0,7,17,29,30,31,37,49,59):
                    now=self.time(day+'T'+f'{hour-offset:02}:{minute:02}')
                    self.assertTrue(primary_due(now));self.assertTrue(watchdog_due(now))
            for hour in range(0,6):
                now=datetime.fromisoformat(day+f'T{hour:02}:59').replace(tzinfo=__import__('zoneinfo').ZoneInfo('Europe/Paris'))
                self.assertFalse(primary_due(now));self.assertFalse(watchdog_due(now))
    def test_delayed_early_publisher_cron_is_not_discarded(self):
        import os,tempfile
        from unittest.mock import patch
        from backend.schedule_gate import main
        clock=Mock();clock.now.return_value=self.time('2026-12-25T07:45')
        with tempfile.NamedTemporaryFile() as output,patch('backend.schedule_gate.datetime',clock),patch.dict(os.environ,{'GITHUB_EVENT_NAME':'schedule','SCHEDULE_CRON':'55 4,5 * * *','GITHUB_OUTPUT':output.name}):
            main();self.assertIn('due=true',Path(output.name).read_text())
    def test_naive_clocks_are_rejected(self):
        for gate in (prepare_due,primary_due,watchdog_due):
            with self.assertRaises(ValueError):gate(datetime(2026,12,25,8))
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
