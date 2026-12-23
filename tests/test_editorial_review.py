import copy,json,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from backend.editorial_review import apply_review
from backend.media_review import body_digest
from backend.export_public import build_snapshots

ROOT=Path(__file__).resolve().parents[1]
class EditorialReviewTests(unittest.TestCase):
 def fixture(self):
  e=json.loads((ROOT/'backend/global-edition-review.json').read_text())['edition'];e['automation']={'status':'validated'}
  r={'edition_date':e['edition_date'],'body_digest':body_digest(e),'edits':[{'id':e['sections'][0]['items'][0]['id'],'fields':{'context':'A source-checked clarification.'},'reason':'Remove an unsupported inference'}],'notice':{'explanation':'Source-checked clarification.','source_url':'https://example.org/review'}}
  return e,r
 def test_exact_revision_is_required_and_changes_preserve_structure(self):
  e,r=self.fixture();updated=apply_review(e,r,datetime.now(timezone.utc))
  self.assertEqual([len(s['items']) for s in e['sections']],[len(s['items']) for s in updated['sections']]);self.assertEqual(e['sections'][0]['items'][0]['context'],json.loads((ROOT/'backend/global-edition-review.json').read_text())['edition']['sections'][0]['items'][0].get('context'))
  changed=copy.deepcopy(e);changed['sections'][0]['items'][0]['summary']='A different published version'
  with self.assertRaises(ValueError):apply_review(changed,r,datetime.now(timezone.utc))
 def test_corrections_cannot_change_ids_or_add_unsupported_items(self):
  e,r=self.fixture()
  for fields in [{'source_ids':['new']},{'image':{}},{'summary':None}]:
   bad=copy.deepcopy(r);bad['edits'][0]['fields']=fields
   with self.assertRaises(ValueError):apply_review(e,bad,datetime.now(timezone.utc))
 def test_correction_notice_is_exported_but_private_review_metadata_is_not(self):
  e,r=self.fixture();updated=apply_review(e,r,datetime.now(timezone.utc));updated['automation']['secret_note']='NEVER_EXPORT'
  row={'status':'published','edition_date':e['edition_date'],'published_at':'2026-12-23T15:00:00Z','payload':updated}
  with tempfile.TemporaryDirectory() as folder:
   index=build_snapshots([row],[],folder);notice=json.loads((Path(folder)/index['corrections'].removeprefix('/data/')).read_text())
   self.assertEqual(notice[0]['explanation'],r['notice']['explanation']);self.assertNotIn('NEVER_EXPORT',(Path(folder)/index['latest']['path'].removeprefix('/data/')).read_text())
if __name__=='__main__':unittest.main()
