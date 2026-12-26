import copy,unittest
import json,os,sys
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import Mock,patch
from backend.automation import resume_photo_draft

class DraftResumeTests(unittest.TestCase):
    def test_preparation_saves_a_private_draft_without_publishing(self):
        from backend.automation import main
        root=Path(__file__).resolve().parents[1];edition=json.loads((root/'backend/global-edition-review.json').read_text())['edition'];db=Mock(url='https://example.supabase.co/rest/v1/',headers={})
        with patch.object(sys,'argv',['automation','--prepare-only']),patch.dict(os.environ,{'AI_PROVIDER':'test','AI_MODEL':'test'}),patch('backend.pipeline.Database',return_value=db),patch('backend.pipeline.request',return_value=[]),patch('backend.automation.run_pipeline',return_value=(edition,[],{'calls':2})):
            main()
        names=[c.args[0] for c in db.rpc.call_args_list]
        self.assertIn('save_generation',names);self.assertNotIn('publish_reviewed_edition',names);self.assertNotIn('publish_refresh',names)
    def payload(self):
        return {'edition_date':'2026-12-24','sources':[],'automation':{'generated_at':'2026-12-24T07:00:00+00:00','evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}},'sections':[{'name':name,'items':[{'id':name,'headline':'The unchanged audited explanation','source_ids':[]}]} for name in ('World Today','Startup Radar')]}
    def attach(self,edition,*args,**kwargs):
        for n,s in enumerate(edition['sections']):
            s['items'][0]['image']={'url':f'https://upload.wikimedia.org/{n}.jpg','source_url':f'https://commons.wikimedia.org/wiki/File:{n}.jpg','credit':'Photographer','caption':'Related real subject','alt':'Real subject','license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/'}
    def test_photo_retry_updates_only_exact_private_draft_then_publishes_without_ai(self):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});saved={}
        def fetch(url,**kwargs):
            if kwargs.get('method')=='PATCH':saved.update(kwargs['data']);return [{'edition_date':'2026-12-24'}]
            return [{'payload':saved['payload']}]
        payload=self.payload();before=copy.deepcopy(payload)
        with patch('backend.automation.attach_photos',side_effect=self.attach):
            result=resume_photo_draft(payload,db,'2026-12-24',datetime(2026,12,24,8,tzinfo=timezone.utc),{}, {'max_photo_lookups':32},fetch)
        self.assertEqual(payload,before);self.assertEqual(result['sections'][0]['items'][0]['headline'],before['sections'][0]['items'][0]['headline'])
        db.rpc.assert_called_once_with('publish_reviewed_edition',{'p_day':'2026-12-24'})
    def test_missing_photo_never_changes_draft_or_calls_publish(self):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});fetch=Mock()
        with patch('backend.automation.attach_photos'):
            with self.assertRaisesRegex(ValueError,'missing'):
                resume_photo_draft(self.payload(),db,'2026-12-24',datetime(2026,12,24,8,tzinfo=timezone.utc),{}, {'max_photo_lookups':32},fetch)
        fetch.assert_not_called();db.rpc.assert_not_called()
    def test_text_first_uses_existing_publication_rpc_without_table_write_or_photo_calls(self):
        payload=self.payload();db=Mock(url='https://example.supabase.co/rest/v1/',headers={});fetch=Mock(return_value=[{'payload':payload}])
        with patch('backend.automation.attach_photos') as images:
            result=resume_photo_draft(payload,db,'2026-12-24',datetime(2026,12,24,8,tzinfo=timezone.utc),{}, {'publish_text_first':True},fetch)
        self.assertEqual(result,payload);images.assert_not_called();self.assertEqual(fetch.call_count,1)
        self.assertNotIn('method',fetch.call_args.kwargs);db.rpc.assert_called_once_with('publish_reviewed_edition',{'p_day':'2026-12-24'})
    def test_expired_prepared_content_is_not_published_or_regenerated(self):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});fetch=Mock()
        with self.assertRaisesRegex(ValueError,'expired'):
            resume_photo_draft(self.payload(),db,'2026-12-24',datetime(2026,12,24,14,tzinfo=timezone.utc),{}, {'publish_text_first':True},fetch)
        db.rpc.assert_not_called();fetch.assert_not_called()
    def test_changed_private_draft_cannot_be_overwritten_or_published(self):
        db=Mock(url='https://example.supabase.co/rest/v1/',headers={});fetch=Mock(return_value=[])
        with patch('backend.automation.attach_photos',side_effect=self.attach):
            with self.assertRaisesRegex(ValueError,'draft changed'):
                resume_photo_draft(self.payload(),db,'2026-12-24',datetime(2026,12,24,8,tzinfo=timezone.utc),{}, {'max_photo_lookups':32},fetch)
        db.rpc.assert_not_called()
