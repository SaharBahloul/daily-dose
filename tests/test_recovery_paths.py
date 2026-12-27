import copy,json,os,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import Mock,patch
from backend.automation import main
from backend.freshness_watchdog import recover
from backend.retries import RetryDeferred,recover_retry_slot
from backend.verify_delivery import main as verify

class RecoveryPaths(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(timezone.utc)
        from backend.schedule_gate import PARIS
        self.day=self.now.astimezone(PARIS).date().isoformat()
        self.db=Mock(url='https://example.supabase.co/rest/v1/',headers={})
    def prepared(self):
        return {'edition_date':self.day,'sections':[], 'sources':[], 'automation':{'status':'validated','generated_at':self.now.isoformat(),'evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}}}
    def test_prepared_edition_is_reused_before_any_claim_or_ai_call(self):
        payload=self.prepared()
        request=Mock(side_effect=[[],[{'payload':payload}],[{'payload':payload}]])
        with patch('sys.argv',['automation','--retry-failed']),patch('backend.pipeline.Database',return_value=self.db),patch('backend.pipeline.request',request),patch('backend.automation.run_pipeline') as pipeline:
            main();pipeline.assert_not_called()
        self.assertEqual([c.args[0] for c in self.db.rpc.call_args_list],['publish_reviewed_edition'])
    def test_second_preparation_does_not_publish_or_pay_again(self):
        with patch('sys.argv',['automation','--prepare-only','--retry-failed']),patch('backend.pipeline.Database',return_value=self.db),patch('backend.pipeline.request',side_effect=[[],[{'payload':self.prepared()}]]),patch('backend.automation.run_pipeline') as pipeline:
            main();pipeline.assert_not_called();self.db.rpc.assert_not_called()
    def test_unaudited_prepared_content_is_preserved_and_never_published(self):
        payload=self.prepared();payload['automation']['evidence_audit']={}
        with patch('sys.argv',['automation']),patch('backend.pipeline.Database',return_value=self.db),patch('backend.pipeline.request',side_effect=[[],[{'payload':payload}]]),patch('backend.automation.run_pipeline') as pipeline:
            with self.assertRaisesRegex(SystemExit,'lacks a completed audit'):main()
            pipeline.assert_not_called();self.db.rpc.assert_not_called()
    def test_lost_generation_race_never_reaches_ai(self):
        self.db.rpc.return_value=False
        with patch('sys.argv',['automation']),patch('backend.pipeline.Database',return_value=self.db),patch('backend.pipeline.request',return_value=[]),patch('backend.automation.run_pipeline') as pipeline:
            with self.assertRaisesRegex(SystemExit,'already reserved'):main()
            pipeline.assert_not_called()
    def test_failed_generation_cooldown_does_not_consume_a_new_attempt(self):
        row={'token':'00000000-0000-0000-0000-000000000001','status':'failed','started_at':self.now.isoformat()}
        req=Mock(return_value=[row])
        with self.assertRaises(RetryDeferred):recover_retry_slot(self.db,self.day,self.now,req,min_retry_minutes=60)
        req.assert_called_once()
        req=Mock(side_effect=[[row],[row]])
        self.assertTrue(recover_retry_slot(self.db,self.day,self.now+timedelta(minutes=61),req,min_retry_minutes=60))
    def test_only_explicit_owner_operator_retry_bypasses_cooldown(self):
        for operator,minutes in [('false',45),('true',0)]:
            with patch.dict(os.environ,{'OPERATOR_RETRY':operator}),patch('sys.argv',['automation','--retry-failed']),patch('backend.pipeline.Database',return_value=self.db),patch('backend.pipeline.request',return_value=[]),patch('backend.retries.attempt_spacing',return_value=45),patch('backend.retries.recover_retry_slot',side_effect=RetryDeferred('test cooldown')) as retry,patch('backend.automation.run_pipeline') as pipeline:
                main();self.assertEqual(retry.call_args.kwargs['min_retry_minutes'],minutes);pipeline.assert_not_called()
    def test_watchdog_dispatches_export_only_for_database_saved_edition(self):
        req=Mock(side_effect=[{'latest':{}},{'workflow_runs':[]},[{'edition_date':self.day}],b''])
        with patch.dict(os.environ,{'SUPABASE_URL':'https://example.supabase.co','SUPABASE_PUBLIC_KEY':'publishable-test'}):
            self.assertEqual(recover(self.now,'SaharBahloul/daily-dose','token',req),'export_dispatched')
        self.assertEqual(req.call_args.kwargs['data']['inputs'],{'export_only':'true'})
    def test_watchdog_does_not_allow_stale_queued_run_to_block_recovery(self):
        queued={'id':1,'status':'queued','created_at':(self.now-timedelta(hours=2)).isoformat()}
        req=Mock(side_effect=[{'latest':{}},{'workflow_runs':[queued]},b''])
        with patch.dict(os.environ,{'SUPABASE_URL':'','SUPABASE_PUBLIC_KEY':''}):
            self.assertEqual(recover(self.now,'SaharBahloul/daily-dose','token',req),'recovery_dispatched')
    def test_delivery_cannot_pass_using_yesterday_export(self):
        root=Path(__file__).resolve().parents[1]/'frontend/public/data/index.json'
        self.assertTrue(root.exists())
        with patch('sys.argv',['verify','--require-today','--timeout-seconds','0']),patch('backend.publication_state.current_publication',return_value=False),patch('backend.verify_delivery.delivered') as delivered:
            with self.assertRaisesRegex(SystemExit,'not a complete current'):verify()
            delivered.assert_not_called()
    def test_supabase_export_without_today_keeps_previous_files(self):
        from backend.export_public import main as export
        with patch('backend.export_public.Database',return_value=self.db),patch('backend.export_public.request',return_value=[]),patch('backend.export_public.build_snapshots') as build:
            with self.assertRaisesRegex(ValueError,'previous CDN files retained'):export()
            build.assert_not_called()
    def test_provider_schema_enforces_the_existing_summary_floor_for_every_section(self):
        from backend.schema import with_evidence
        schema=with_evidence([])
        for name,section in schema['properties']['sections']['properties'].items():
            self.assertEqual(section['items']['properties']['summary']['minLength'],35,name)
    def test_startup_freshness_uses_event_date_not_recent_retrospective_date(self):
        from backend.automation import retrospective_startup,startup_event_current
        self.assertTrue(retrospective_startup({'title':'TechCabal’s 2026 story: The people we met and things we built'}))
        for date in ('2026-01-01','2026-02-01','2026-12-18',None):self.assertFalse(startup_event_current({'event_date':date},'2026-12-26'))
        for date in ('2026-12-20','2026-12-24','2026-12-26'):self.assertTrue(startup_event_current({'event_date':date},'2026-12-26'))
        self.assertFalse(startup_event_current({'event_date':'2026-12-27'},'2026-12-26'))
    def test_prepare_and_publish_cannot_displace_each_others_pending_runs(self):
        root=Path(__file__).resolve().parents[1]/'.github/workflows'
        import re
        groups=[re.search(r'group: ([^\n]+)',(root/p).read_text()).group(1) for p in ('daily-edition.yml','prepare-edition.yml')]
        self.assertNotEqual(groups[0],groups[1])
if __name__=='__main__':unittest.main()
