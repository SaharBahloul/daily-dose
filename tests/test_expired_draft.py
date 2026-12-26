"""An expired prepared draft must neither be published nor block the whole day."""
import copy,json,os,unittest,urllib.parse
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from backend.automation import main,release_expired_draft
from backend.schedule_gate import PARIS

class FakeDatabase:
    """Small PostgREST/RPC stand-in that applies the same filters as production."""
    url='https://example.supabase.co/rest/v1/';headers={}
    def __init__(self,editions,logs):self.editions=editions;self.logs=logs;self.fail_edition_delete=False
    def request(self,url,data=None,headers=None,method='GET',**kwargs):
        parsed=urllib.parse.urlsplit(url);table=parsed.path.rsplit('/',1)[1];rows=getattr(self,'logs' if table=='generation_logs' else 'editions')
        def match(row):
            for key,value in urllib.parse.parse_qsl(parsed.query):
                if key in ('select','order','limit'):continue
                op,expected=value.split('.',1)
                actual=row['payload']['automation']['generated_at'] if key.startswith('payload->') else row[key]
                if op=='eq' and actual!=expected:return False
                if op=='lt' and not datetime.fromisoformat(actual)<datetime.fromisoformat(expected):return False
            return True
        found=[r for r in rows if match(r)]
        if method=='DELETE':
            if table=='editions' and self.fail_edition_delete:raise OSError('database unavailable')
            for row in found:rows.remove(row)
        return copy.deepcopy(found)
    def rpc(self,name,args):
        day=args['p_day']
        if name=='claim_generation':
            if any(r['edition_date']==day for r in self.editions+self.logs):return False
            self.logs.append({'edition_date':day,'token':args['p_token'],'status':'running','started_at':datetime.now(PARIS).isoformat()});return True
        if name=='save_generation':
            self.editions.append({'edition_date':day,'status':'draft','published_at':None,'payload':args['p_payload']})
            next(r for r in self.logs if r['token']==args['p_token'])['status']='draft';return None
        if name=='publish_reviewed_edition':
            row=next(r for r in self.editions if r['edition_date']==day and r['status']=='draft');row.update(status='published',published_at=datetime.now(PARIS).isoformat());return None
        raise AssertionError('Unexpected RPC '+name)

class ExpiredDraftTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime.now(PARIS);self.day=self.now.date().isoformat()
    def payload(self,hours):
        return {'edition_date':self.day,'sections':[],'sources':[],'automation':{'status':'validated','generated_at':(self.now-timedelta(hours=hours)).isoformat(),'evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}}}
    def database(self,hours):
        started=(self.now-timedelta(hours=hours,minutes=3)).isoformat()
        return FakeDatabase([{'edition_date':self.day,'status':'draft','published_at':None,'payload':self.payload(hours)}],[{'edition_date':self.day,'token':'old','status':'draft','started_at':started}])
    def run_main(self,db,argv):
        fresh=self.payload(0);fresh['automation']['photos']={}
        with patch('sys.argv',['automation']+argv),patch.dict(os.environ,{'AI_PROVIDER':'test','AI_MODEL':'test'}),patch('backend.pipeline.Database',return_value=db),patch('backend.pipeline.request',side_effect=db.request),patch('backend.automation.history',return_value={'terms':[],'fact_urls':[],'used_images':[],'startup_urls':[]}),patch('backend.automation.run_pipeline',return_value=(fresh,[],{'calls':2,'photos':0})) as generate:
            main()
        return generate
    def test_expired_draft_is_replaced_by_one_fresh_generation_then_published(self):
        db=self.database(7);generate=self.run_main(db,['--retry-failed'])
        generate.assert_called_once()
        self.assertEqual([r['status'] for r in db.editions],['published'])
        self.assertEqual(db.editions[0]['payload']['automation']['generated_at'],self.now.isoformat())
    def test_fresh_draft_is_still_reused_without_ai(self):
        db=self.database(1);generate=self.run_main(db,['--retry-failed'])
        generate.assert_not_called();self.assertEqual(db.editions[0]['status'],'published')
    def test_release_never_touches_published_newer_or_active_rows(self):
        old=self.payload(7);db=self.database(7);db.editions[0].update(status='published');db.logs[0].update(status='running')
        release_expired_draft(db,self.day,self.now,old,db.request)
        self.assertEqual((len(db.editions),len(db.logs)),(1,1))
        newer=self.database(1);release_expired_draft(newer,self.day,self.now,old,newer.request)
        self.assertEqual((len(newer.editions),len(newer.logs)),(1,1))
        with self.assertRaisesRegex(ValueError,'expired'):release_expired_draft(newer,self.day,self.now,self.payload(1),newer.request)
    def test_partial_release_recovers_on_the_next_run(self):
        db=self.database(7);db.fail_edition_delete=True
        with self.assertRaises(OSError):self.run_main(db,['--retry-failed'])
        self.assertEqual(db.editions[0]['status'],'draft');db.fail_edition_delete=False
        self.run_main(db,['--retry-failed']).assert_called_once();self.assertEqual(db.editions[0]['status'],'published')
if __name__=='__main__':unittest.main()
