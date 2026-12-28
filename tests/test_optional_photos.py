"""Photos are searched after publication, stay relevant and can never harm the text."""
import copy,json,re,unittest,urllib.parse
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock,patch
from backend import optional_photos
from backend.export_public import ARTICLE_FIELDS
from backend.media_review import body_digest
from backend.photos import fallback_queries,queries,valid_photo
from backend.refresh_photos import prepare
from backend.retrieval import USER_AGENT,licensed_photo
from backend.schedule_gate import PARIS

ROOT=Path(__file__).resolve().parents[1]
CONFIG=json.loads((ROOT/'backend/config.json').read_text())

def page(name,description='A real place',license='CC BY 4.0'):
    return {'title':'File:'+name+'.jpg','imageinfo':[{'mime':'image/jpeg','thumburl':'https://upload.wikimedia.org/'+urllib.parse.quote(name)+'.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:'+urllib.parse.quote(name)+'.jpg','extmetadata':{'LicenseShortName':{'value':license},'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'},'Artist':{'value':'A photographer'},'ImageDescription':{'value':description},'Categories':{'value':''}}}]}

class OptionalPhotoPipelineTests(unittest.TestCase):
    def edition(self):
        item=lambda i,h,**k:{'id':i,'headline':h,'summary':h+' is explained here.','context':'','category':'News','source_ids':[],**k}
        names=['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']
        items=[[item('haiti','Haiti Bars Former Presidents',region='Latin America')],[item('dc','Startup Opens Data Center',photo_query='Data center')],[],[],[],[item('word','Embargo',term='Embargo')],[item('netflix','Netflix Released a Film',photo_query='Netflix headquarters')]]
        return {'edition_date':datetime.now(PARIS).date().isoformat(),'sections':[{'name':n,'items':x} for n,x in zip(names,items)],'sources':[],'automation':{'status':'validated','evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}}}
    def wikimedia(self,url,**kwargs):
        """Answers like Commons search; Wikipedia and Openverse are unavailable."""
        parts=urllib.parse.urlsplit(url);query=dict(urllib.parse.parse_qsl(parts.query))
        if kwargs.get('method')=='HEAD':return b''
        if parts.hostname=='commons.wikimedia.org' and 'gsrsearch' in query:
            name=query['gsrsearch'].removeprefix('file: ');return {'query':{'pages':{'1':page(name+' view')}}}
        raise OSError('unavailable')
    def test_real_search_adds_licensed_photos_and_keeps_every_word(self):
        e=self.edition();row={'payload':e,'published_at':'2026-12-28T05:25:12+00:00'};before=copy.deepcopy(e)
        with patch('backend.photos.time.sleep'):result=prepare(row,{},self.wikimedia,{**CONFIG,'cached_photo_enrichment':False,'photo_all_sections':True})
        self.assertEqual(e,before);out=result['edition'];images={a['id']:a.get('image') for s in out['sections'] for a in s['items']}
        self.assertTrue(all(valid_photo(images[i]) for i in ('haiti','dc','netflix')),images);self.assertIsNone(images['word'])
        out['automation']=before['automation'];self.assertEqual(body_digest(out),body_digest(before))
    def test_total_photo_outage_changes_nothing(self):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});e=self.edition();row={'edition_date':e['edition_date'],'status':'published','published_at':datetime.now(PARIS).isoformat(),'payload':e}
        def req(url,**k):
            if 'supabase' in url:return [copy.deepcopy(row)]
            raise OSError('offline')
        with patch('backend.optional_photos.Database',return_value=db),patch('backend.optional_photos.request',side_effect=req),patch('backend.optional_photos.history',return_value={}),patch('backend.optional_photos.extend_history',side_effect=lambda h,_:h),patch('backend.photos.time.sleep'):optional_photos.main()
        db.rpc.assert_not_called()
    def test_optional_job_really_searches(self):
        source=(ROOT/'backend/optional_photos.py').read_text();self.assertIn('cached_photo_enrichment=False',source)
    def test_photo_subjects_stay_private(self):
        self.assertFalse({'photo_query','photo_context_query'}&set(ARTICLE_FIELDS))
    def test_place_is_where_the_event_happened(self):
        for headline,expected in [('Russian Aerial Strikes Kill at Least 12 in Ukraine','Kyiv'),('Haiti Bars Former Presidents','Port-au-Prince'),('US Strikes Military Facilities in Cuba','Havana'),('Ousted PM Plans Return to Bangladesh','Dhaka')]:
            self.assertEqual(fallback_queries({'headline':headline,'region':'Global'})[0],expected)
        self.assertEqual(fallback_queries({'headline':'Join us in the discussion'}),[])
    def test_generic_server_room_is_last(self):
        found=queries({'headline':'AI payments startup raises funding','photo_query':'Company office','source_ids':[]},{})
        self.assertEqual(found[0],'Company office');self.assertEqual(found[-1],'computer server racks');self.assertIn('Payment terminal',found)
    def test_graphic_or_unlicensed_images_are_refused(self):
        fetch=Mock(return_value=b'')
        self.assertIsNotNone(licensed_photo(page('Kyiv view'),'Kyiv',fetch))
        self.assertIsNone(licensed_photo(page('Kyiv view','Wounded civilians after a strike'),'Kyiv',fetch))
        self.assertIsNone(licensed_photo(page('Kyiv view',license='All rights reserved'),'Kyiv',fetch))
    def test_place_photo_never_shows_another_disaster(self):
        neutral=Mock(return_value=b'');neutral.modern=True;neutral.neutral=True
        self.assertIsNone(licensed_photo(page('Downtown Port au Prince after earthquake'),'Port-au-Prince',neutral))
        self.assertIsNone(licensed_photo(page('Kyiv square','Euromaidan protest'),'Kyiv',neutral))
        self.assertIsNotNone(licensed_photo(page('Beirut Corniche','Seafront of Beirut'),'Beirut',neutral))
    def test_old_or_tiny_photos_are_refused_for_current_stories(self):
        modern=Mock(return_value=b'');modern.modern=True;modern.neutral=False;facts=Mock(return_value=b'');facts.modern=False;facts.neutral=False
        self.assertIsNone(licensed_photo(page('Capitol1846'),'United States Capitol',modern))
        for date,expected in [('circa 1907',False),('1846-01-01',False),('2019-05-02 10:00:00',True)]:
            p=page('Central Market Port-au-Prince');p['imageinfo'][0]['extmetadata']['DateTimeOriginal']={'value':date}
            self.assertEqual(licensed_photo(p,'Port-au-Prince',modern) is not None,expected,date)
            self.assertIsNotNone(licensed_photo(p,'Port-au-Prince',facts))
        small=page('Biotechnology laboratory');small['imageinfo'][0]['thumbwidth']=339
        self.assertIsNone(licensed_photo(small,'biotechnology laboratory',modern))
    def test_rejected_photo_is_replaced_and_the_others_stay(self):
        from backend.photos import REJECTED
        e=self.edition();good=licensed_photo(page('Port-au-Prince seafront'),'Port-au-Prince',Mock(return_value=b''));bad={**good,'source_url':sorted(REJECTED)[0]}
        e['sections'][0]['items'][0]['image']=good;e['sections'][1]['items'][0]['image']=bad
        with patch('backend.photos.time.sleep'):out=prepare({'payload':e,'published_at':'2026-12-28T05:25:12+00:00'},{},self.wikimedia,{**CONFIG,'cached_photo_enrichment':False,'photo_all_sections':True})['edition']
        self.assertEqual(out['sections'][0]['items'][0]['image'],good);self.assertNotEqual(out['sections'][1]['items'][0].get('image'),bad)
    def test_project_identity_and_isolated_trigger(self):
        self.assertIn('github.com/SaharBahloul/daily-dose',USER_AGENT)
        workflow=(ROOT/'.github/workflows/daily-edition.yml').read_text();job=workflow[workflow.index('\n  photos:'):]
        self.assertIn('continue-on-error: true',job);self.assertIn('needs: edition',job)
        self.assertNotIn('needs: photos',workflow)
    def test_every_place_pattern_compiles(self):
        for row in json.loads((ROOT/'backend/photo-places.json').read_text()):re.compile(row['pattern'],re.I);self.assertTrue(row['query'])
if __name__=='__main__':unittest.main()
