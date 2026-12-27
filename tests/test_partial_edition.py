"""Publish what is verified, never what is not, and complete the day later."""
import copy,json,os,unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import Mock,patch
from backend.automation import PARIS,main,merge_additions,quality,run_pipeline
from backend.freshness_watchdog import live_today,recover
from backend.publication_state import PARTIAL,TOPUP,complete_reader,current_publication,needs_topup,readable
import tests.test_automation as base

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'backend/config.json').read_text())

class PartialEditionTests(unittest.TestCase):
    fixture=base.AutomationTests.fixture
    def short(self,**remaining):
        e,s=self.fixture();index={'world':0,'startup':1,'trends':2,'career':3,'words':5,'facts':6}
        for name,count in remaining.items():e['sections'][index[name]]['items']=e['sections'][index[name]]['items'][:count]
        return e,s
    def generate(self,e,s,repair=None,topup=False,previous=None):
        from backend import pipeline
        audit=Mock(side_effect=[(copy.deepcopy(e),{}),repair or (copy.deepcopy(e),{})])
        with patch('backend.automation.collect_sources',return_value=s),patch.object(pipeline,'_model_call_count',2):
            result,_,_=run_pipeline(CONFIG,e['edition_date'],datetime(2026,12,23,tzinfo=PARIS),previous or {},lambda *a,**k:{},Mock(side_effect=lambda *a:(copy.deepcopy(e),{})),audit,topup=topup)
        return result,audit
    def live(self,hours=0,**remaining):
        now=datetime.now(PARIS);day=now.date().isoformat();e,s=self.short(**(remaining or {'startup':3}))
        result=quality(copy.deepcopy(e),s,e['edition_date'],CONFIG,floors=PARTIAL);result['automation']['evidence_audit']={'status':'completed','source_policy':'public-platforms-v1'}
        for section in result['sections']:section['updated_at']=(now-timedelta(hours=hours)).isoformat()
        result['edition_date']=day
        return {'edition_date':day,'published_at':now.isoformat(),'status':'published','payload':result},now
    def test_each_december_27_shortage_is_published_after_the_correction(self):
        for shortage in ({'facts':1},{'startup':3},{'world':4}):
            e,s=self.short(**shortage);result,audit=self.generate(e,s)
            self.assertEqual(audit.call_count,2,shortage);self.assertTrue(readable(result));self.assertFalse(complete_reader(result))
    def test_unavailable_correction_keeps_the_audited_draft(self):
        e,s=self.short(startup=3)
        from backend import pipeline
        audit=Mock(side_effect=[(copy.deepcopy(e),{}),RuntimeError('quota')])
        with patch('backend.automation.collect_sources',return_value=s),patch.object(pipeline,'_model_call_count',2):
            result,_,_=run_pipeline(CONFIG,e['edition_date'],datetime(2026,12,23,tzinfo=PARIS),{},lambda *a,**k:{},Mock(side_effect=lambda *a:(copy.deepcopy(e),{})),audit)
        self.assertTrue(readable(result))
    def test_too_little_content_is_never_published(self):
        for shortage in ({'facts':0},{'startup':1},{'world':2},{'words':2},{'trends':0,'career':0}):
            e,s=self.short(**shortage)
            with self.assertRaises(ValueError,msg=shortage):self.generate(e,s)
    def test_partial_mode_does_not_relax_any_truth_check(self):
        for section,changes in [(0,{'summary':'A false statistic of 9999999 people was reported here.'}),(1,{'event_date':'2026-01-02'}),(0,{'source_ids':['unknown']})]:
            e,s=self.fixture();e['sections'][section]['items'][0].update(changes)
            for floors in (PARTIAL,TOPUP):
                with self.assertRaises(ValueError):quality(copy.deepcopy(e),s,e['edition_date'],CONFIG,floors=floors)
    def test_topup_window_and_completeness(self):
        row,now=self.live();self.assertTrue(current_publication(row,now));self.assertTrue(needs_topup(row,now))
        row,now=self.live(hours=5);self.assertFalse(needs_topup(row,now))
        full,_=self.fixture();row['payload']=full
        for section in full['sections']:section['updated_at']=now.isoformat()
        self.assertFalse(needs_topup(row,now))
    def test_merge_adds_only_to_short_sections_and_never_edits_live_text(self):
        full,s=self.fixture();full=quality(copy.deepcopy(full),s,full['edition_date'],CONFIG,floors=PARTIAL)
        row,_=self.live(startup=3);before=copy.deepcopy(row['payload'])
        merged,added=merge_additions(row['payload'],full)
        self.assertEqual(row['payload'],before);self.assertTrue(added)
        for old,new in zip(before['sections'],merged['sections']):
            self.assertEqual(new['items'][:len(old['items'])],old['items'])
            if old['name']!='Startup Radar':self.assertEqual(len(new['items']),len(old['items']))
        self.assertTrue(complete_reader(merged))
        ids=[a['id'] for x in merged['sections'] for a in x['items']];self.assertEqual(len(ids),len(set(ids)))
        known={x['id'] for x in merged['sources']};self.assertTrue(all(r in known for x in merged['sections'] for a in x['items'] for r in a['source_ids']))
        self.assertEqual(merge_additions(merged,full)[1],[])
    def topup(self,row,logs,pipeline):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});db.rpc.return_value=True
        def req(url,**k):return copy.deepcopy(logs) if 'generation_logs' in url else [copy.deepcopy(row)]
        with patch('sys.argv',['automation','--retry-failed']),patch.dict(os.environ,{'AI_PROVIDER':'test','AI_MODEL':'test'}),patch('backend.pipeline.Database',return_value=db),patch('backend.pipeline.request',side_effect=req),patch('backend.automation.run_pipeline',pipeline):main()
        return db
    def test_topup_uses_revision_preserving_refresh(self):
        row,_=self.live(startup=3);full,s=self.fixture();full=quality(full,s,full['edition_date'],CONFIG,floors=PARTIAL)
        pipeline=Mock(return_value=(full,s,{'calls':2,'photos':0}));db=self.topup(row,[],pipeline)
        self.assertTrue(pipeline.call_args.kwargs['topup']);self.assertEqual([c.args[0] for c in db.rpc.call_args_list],['claim_refresh','publish_refresh'])
        args=db.rpc.call_args.args[1];self.assertEqual(args['p_expected_published_at'],row['published_at']);self.assertEqual(args['p_payload']['edition_date'],row['edition_date']);self.assertTrue(complete_reader(args['p_payload']))
    def test_failed_or_empty_topup_leaves_the_live_edition_alone(self):
        row,_=self.live(startup=3)
        for pipeline in (Mock(side_effect=RuntimeError('AI down')),Mock(return_value=(row['payload'],[],{'calls':2,'photos':0}))):
            db=self.topup(row,[],pipeline);self.assertEqual([c.args[0] for c in db.rpc.call_args_list],['claim_refresh','fail_generation'])
    def test_topup_cooldown_and_full_editions_use_no_ai(self):
        pipeline=Mock();row,now=self.live(startup=3)
        self.topup(row,[{'status':'draft','started_at':(now-timedelta(minutes=5)).isoformat()}],pipeline).rpc.assert_not_called()
        row,_=self.live(hours=5,startup=3);self.topup(row,[],pipeline).rpc.assert_not_called();pipeline.assert_not_called()
    def test_watchdog_treats_partial_as_live_but_requests_a_topup(self):
        row,now=self.live(startup=3);latest={'edition_date':row['edition_date'],'published_at':row['published_at'],'path':'/data/editions/current.json'}
        now=datetime.now(PARIS)
        self.assertTrue(live_today(now,Mock(side_effect=[{'latest':latest},copy.deepcopy(row)])))
        fetch=Mock(side_effect=[{'latest':latest},copy.deepcopy(row),{'workflow_runs':[]},b''])
        self.assertEqual(recover(now,'SaharBahloul/daily-dose','test-token',fetch),'topup_dispatched')
        self.assertEqual(fetch.call_args.kwargs['data'],{'ref':'main','inputs':{'retry_failed':'true'}})
    def test_recently_used_pages_are_not_offered_again(self):
        from backend.freshness import canonical_url
        e,s=self.fixture();used=next(x for x in s if x['id']==e['sections'][0]['items'][0]['source_ids'][0]);seen=[]
        def gen(evidence,*a):seen.extend(x['url'] for x in evidence);raise RuntimeError('stop')
        with patch('backend.automation.collect_sources',return_value=s),self.assertRaises(RuntimeError):
            run_pipeline(CONFIG,e['edition_date'],datetime(2026,12,23,tzinfo=PARIS),{'read_urls':[canonical_url(used['url'])]},lambda *a,**k:{},gen,Mock(),topup=True)
        self.assertNotIn(used['url'],seen);self.assertTrue(seen)
if __name__=='__main__':unittest.main()
