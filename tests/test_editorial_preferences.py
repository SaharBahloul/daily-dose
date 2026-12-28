"""Startup relevance and fuller texts improve an edition but can never block it."""
import copy,json,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch
from backend import pipeline
from backend.automation import PARIS,prefer_developments,run_pipeline,startup_development,thin_items
from backend.publication_state import complete_reader,readable
import tests.test_automation as base

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'backend/config.json').read_text())
NOW=datetime(2026,12,23,tzinfo=PARIS)

class EditorialPreferenceTests(unittest.TestCase):
    def edition(self,on_topic=5,detail='short'):
        """Fixture with real-looking startup headlines and long evidence texts."""
        e,s=base.AutomationTests.fixture(self);sources={x['id']:x for x in s}
        for i,a in enumerate(e['sections'][1]['items']):
            good=i<on_topic
            a['headline']=('Company '+chr(65+i)+' raises seed funding') if good else 'Officials inspect facility '+chr(65+i)
            for r in a['source_ids']:sources[r]['title']=a['headline']
        for x in s:x['text']=x['text']+(' More supported background is explained in this sentence.'*30)
        self.lengthen(e,10 if detail=='long' else 2)
        return e,s
    def lengthen(self,e,sentences=10):
        for section in e['sections'][:4]:
            for a in section['items']:a['summary']='Supported background is explained in this sentence. '*sentences
        return e
    def run_day(self,e,s,replies,calls=2):
        audit=Mock(side_effect=[r if isinstance(r,Exception) else (copy.deepcopy(r),{}) for r in [e]+replies])
        with patch('backend.automation.collect_sources',return_value=s),patch.object(pipeline,'_model_call_count',calls):
            result,_,_=run_pipeline(CONFIG,e['edition_date'],NOW,{},lambda *a,**k:{},Mock(side_effect=lambda *a:(copy.deepcopy(e),{})),audit)
        return result,audit
    def test_classifier_matches_real_published_headlines(self):
        for title in ['BionIT Labs raises €6.7 million','Partex.AI acquires digital health platform Altibbi','Resquad AI debuts Arabic-first vibe coding platform','Qlub receives venture debt from Beltone','Monash diabetes spinout scores $2 million seed round','Oviva agrees to buy HelloBetter as part of expansion']:
            self.assertTrue(startup_development(title),title)
        for title in ['FaceStealer operation linked to AI-powered crypto theft','Ola Consumer group faces loan default crisis','Jio Payments Bank hit by alleged cyber fraud','Nigeria Inspects Data Centers Before Deadline','Amazon Europe SAS Director on AI Adoption Myths','Startup IPOs In 2027: A Bigger Pipeline, But A Higher Bar']:
            self.assertFalse(startup_development(title),title)
    def test_off_topic_items_go_first_but_never_below_the_floor(self):
        for good,expected in [(5,5),(4,4),(3,3),(1,2),(0,2)]:
            e,s=self.edition(on_topic=good);kept,notes=prefer_developments(e,s,2)
            self.assertEqual(len(kept['sections'][1]['items']),expected);self.assertEqual(len(notes),len(e['sections'][1]['items'])-expected)
    def test_preference_error_returns_the_original_draft(self):
        broken={'sections':[]};self.assertEqual(prefer_developments(broken,[],2),(broken,[]))
    def test_every_startup_off_topic_still_publishes(self):
        e,s=self.edition(on_topic=0,detail='long');result,_=self.run_day(e,s,[e])
        self.assertTrue(readable(result));self.assertEqual(len(result['sections'][1]['items']),2)
    def test_short_texts_are_expanded_with_one_request(self):
        e,s=self.edition();longer=self.lengthen(copy.deepcopy(e));result,audit=self.run_day(e,s,[longer])
        self.assertEqual(audit.call_count,2);self.assertTrue(complete_reader(result));self.assertEqual(thin_items(result,s),[])
    def test_every_expansion_failure_keeps_the_valid_edition(self):
        e,s=self.edition();invented=self.lengthen(copy.deepcopy(e))
        for a in invented['sections'][0]['items']:a['summary']+=' An invented total of 9999999 people.'
        fewer=self.lengthen(copy.deepcopy(e));fewer['sections'][5]['items'].pop()
        for reply in (RuntimeError('quota'),TypeError('bad reply'),e,invented,fewer,{'sections':None}):
            result,audit=self.run_day(e,s,[reply]);self.assertEqual(audit.call_count,2);self.assertTrue(complete_reader(result))
            self.assertEqual([a['summary'] for a in result['sections'][0]['items']],[a['summary'] for a in e['sections'][0]['items']])
    def test_no_expansion_without_a_spare_request_or_when_sources_are_short(self):
        e,s=self.edition();result,audit=self.run_day(e,s,[],calls=CONFIG['max_calls']);self.assertEqual(audit.call_count,1);self.assertTrue(complete_reader(result))
        for x in s:x['text']=x['text'][:60]
        self.assertEqual(thin_items(e,s),[])
if __name__=='__main__':unittest.main()
