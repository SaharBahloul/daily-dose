"""One bad AI item must be dropped, never published, and never sink the edition."""
import copy,json,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch
from zoneinfo import ZoneInfo
from backend.automation import budget,quality,run_pipeline,supported_draft,trim_surplus
from backend.schema import resolve_quotes,with_evidence
import tests.test_automation as base

ROOT=Path(__file__).resolve().parents[1]
RULES=dict(minimum_articles=5)

class SpareCandidateTests(unittest.TestCase):
    fixture=base.AutomationTests.fixture
    def with_extra(self,section,**changes):
        e,s=self.fixture();item=copy.deepcopy(e['sections'][section]['items'][0])
        item.update({'id':'extra-item','headline':'A distinct additional supported item'},**changes)
        e['sections'][section]['items'].append(item);return e,s
    def ids(self,edition,section):return [a['id'] for a in edition['sections'][section]['items']]
    def test_bad_citation_drops_only_its_own_item(self):
        e,s=self.with_extra(0);with_evidence(s)
        for section in e['sections']:
            for a in section['items']:a['evidence_quotes']=[{'source_id':r,'quote_index':0} for r in a['source_ids']]
        e['sections'][0]['items'][-1]['evidence_quotes'][0]['quote_index']=999
        with self.assertRaises(ValueError):resolve_quotes(copy.deepcopy(e),s)
        kept,notes=supported_draft(resolve_quotes(e,s,isolate_invalid=True),s,e['edition_date'])
        self.assertNotIn('extra-item',self.ids(kept,0));self.assertTrue(any('extra-item' in n for n in notes))
        quality(kept,s,e['edition_date'],RULES)
    def test_all_bad_citations_can_never_publish(self):
        e,s=self.fixture();with_evidence(s)
        for section in e['sections']:
            for a in section['items']:a['evidence_quotes']=[{'source_id':'unknown','quote_index':0}]
        kept,_=supported_draft(resolve_quotes(e,s,isolate_invalid=True),s,e['edition_date'])
        with self.assertRaises(ValueError):quality(kept,s,e['edition_date'],RULES)
    def test_stale_startup_short_summary_and_missing_region_are_dropped_individually(self):
        for section,changes in [(1,{'event_date':'2026-01-02'}),(1,{'event_date':None}),(0,{'region':'Nowhere'}),(0,{'summary':'Too short.'})]:
            e,s=self.with_extra(section,**changes);kept,notes=supported_draft(e,s,e['edition_date'])
            self.assertNotIn('extra-item',self.ids(kept,section),changes);self.assertTrue(notes)
            quality(kept,s,e['edition_date'],RULES)
    def test_minimums_are_unchanged(self):
        for section,remaining in [(0,4),(1,3),(5,4),(6,1)]:
            e,s=self.fixture();e['sections'][section]['items']=e['sections'][section]['items'][:remaining]
            with self.assertRaises(ValueError):quality(trim_surplus(e),s,e['edition_date'],RULES)
    def test_surplus_is_trimmed_to_limits_without_losing_a_region(self):
        names=['World Today','Startup Radar','Two Facts of the Day']
        regions=['Europe','Europe','Europe','Asia','Africa','Latin America','Global','North America','Middle East']
        e={'sections':[{'name':names[0],'items':[{'id':str(i),'region':r} for i,r in enumerate(regions)]},{'name':names[1],'items':[{'id':str(i)} for i in range(6)]},{'name':names[2],'items':[{'id':str(i)} for i in range(4)]}]}
        out=trim_surplus(e)
        self.assertEqual([len(x['items']) for x in out['sections']],[7,5,2])
        self.assertEqual({a['region'] for a in out['sections'][0]['items']}-{'Global'},set(regions)-{'Global'})
        self.assertEqual(len(e['sections'][0]['items']),9)
    def test_real_budget_leaves_spares_for_every_section(self):
        config=json.loads((ROOT/'backend/config.json').read_text());rows=[]
        for kind,count,size in [('world',20,6000),('startup',20,1800),('fact',12,2400),('economy',4,4000)]:
            for i in range(count):rows.append({'id':kind+str(i),'kind':kind,'title':'Company raises funding','url':'https://example.org/'+kind+str(i),'text':('A supported report sentence number '+str(i)+' here. ')*(size//42),'allowed_current_news':kind=='world','allowed_startup_report':kind=='startup'})
        chosen=[r['kind'] for r in budget(rows,{'all_term_keys':['x'*12]*600},config)]
        self.assertGreaterEqual(chosen.count('world'),9);self.assertGreaterEqual(chosen.count('startup'),8)
        self.assertGreaterEqual(chosen.count('fact'),4);self.assertGreaterEqual(chosen.count('economy'),2)
    def test_full_pipeline_survives_the_december_27_failures(self):
        from backend import pipeline
        config=json.loads((ROOT/'backend/config.json').read_text());e,s=self.fixture()
        for section,changes in [(6,{'summary':'An unsupported year 1990 appears in this explanation.'}),(1,{'summary':'An acquisition announced with unsupported figure 9999999.'}),(0,{'source_ids':[],'evidence_quotes':[]})]:
            extra=copy.deepcopy(e['sections'][section]['items'][0]);extra.update({'id':'bad-'+str(section),'headline':'Bad extra '+str(section)},**changes);e['sections'][section]['items'].insert(0,extra)
        generate=Mock(side_effect=lambda *a:(copy.deepcopy(e),{}));audit=Mock(side_effect=lambda *a:(copy.deepcopy(e),{}))
        with patch('backend.automation.collect_sources',return_value=s),patch('backend.automation.prefer_developments',side_effect=lambda e,*_:(e,[])),patch('backend.automation.thin_items',return_value=[]),patch.object(pipeline,'_model_call_count',2):
            result,_,_=run_pipeline(config,e['edition_date'],datetime(2026,12,23,tzinfo=ZoneInfo('Europe/Paris')),{},lambda *a,**k:{},generate,audit)
        self.assertEqual(audit.call_count,1)
        self.assertFalse([a['id'] for x in result['sections'] for a in x['items'] if a['id'].startswith('bad-')])
        self.assertEqual(len(result['sections'][6]['items']),2)
if __name__=='__main__':unittest.main()
