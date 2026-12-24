"""Publish a trusted current-day live-test artifact without another AI request."""
import argparse,json,os,uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.pipeline import Database,request
from backend.schema import validate_storage_text
from backend.automation import completed_audit

def main():
    parser=argparse.ArgumentParser();parser.add_argument('artifact');args=parser.parse_args()
    result=json.loads(Path(args.artifact).read_text());edition=result['edition'];day=datetime.now(ZoneInfo('Europe/Paris')).date().isoformat()
    if result.get('status')!='validated_test' or edition.get('automation',{}).get('status')!='validated' or edition.get('automation',{}).get('policy_version')!=2 or edition.get('edition_date')!=day:raise ValueError('Only a trusted current-policy, current-day validated test edition can be published')
    if not completed_audit(edition):raise ValueError('Preview lacks the required completed content/source audit')
    age=(datetime.now(ZoneInfo('Europe/Paris'))-datetime.fromisoformat(edition['automation']['generated_at'])).total_seconds()
    if not 0<=age<=21600:raise ValueError('Preview is expired or future-dated; generate a fresh edition')
    review_path=Path(__file__).parent/'media-review.json'
    if review_path.exists():
        review=json.loads(review_path.read_text())
        if review.get('edition_date')==day and review.get('preview_run')==os.environ.get('PUBLISH_TEST_RUN'):
            from backend.media_review import apply_review
            ledger=json.loads(Path('frontend/public/data/history.json').read_text())
            edition=apply_review(edition,review,request,set(ledger.get('recent_images',{})))
            result.setdefault('usage',{})['photos']=sum(bool(a.get('image')) for s in edition['sections'] for a in s['items'])
            result['usage']['reviewed_media']=True
            print('Applied reviewed photograph corrections; validated text unchanged; no AI calls.')
    from backend.photos import validate_required
    config=json.loads((Path(__file__).parent/'config.json').read_text())
    if config.get('require_all_story_photos',False):validate_required(edition,fetch=request)
    validate_storage_text(edition)
    db=Database();rows=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=published_at',headers=db.headers);token=str(uuid.uuid4())
    if rows and rows[0]['published_at']!=result.get('base_publication'):raise ValueError('Published edition changed since preview; no overwrite')
    claim='claim_refresh' if rows else 'claim_generation'
    if not db.rpc(claim,{'p_day':day,'p_token':token}):raise ValueError('Publication slot is already running')
    try:
        fields={'p_day':day,'p_token':token,'p_payload':edition,'p_usage':result.get('usage',{}),'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']}
        if rows:db.rpc('publish_refresh',{**fields,'p_expected_published_at':rows[0]['published_at']})
        else:db.rpc('save_generation',fields);db.rpc('publish_reviewed_edition',{'p_day':day})
    except Exception:
        db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':'Validated publication failed; existing public edition retained'});raise
    actual=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload,published_at',headers=db.headers)
    if not actual or actual[0]['payload']!=edition:raise ValueError('Published payload does not match validated preview; investigate before exporting')
    print('PUBLISHED VALIDATED EDITION '+day+': all sections replaced atomically. No new AI calls; previous revision retained.')
if __name__=='__main__':main()
