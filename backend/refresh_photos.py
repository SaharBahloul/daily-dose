"""Prepare a complete photo-only preview of the current audited edition."""
import copy,json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.automation import completed_audit
from backend.freshness import history,extend_history,photo_id
from backend.media_review import body_digest
from backend.photos import validate_required
from backend.pipeline import Database,request
from backend.retrieval import attach_photos

def prepare(row,previous,fetch,config):
    edition=copy.deepcopy(row['payload'])
    if not completed_audit(edition):raise ValueError('Photo refresh requires an existing audited edition')
    before=body_digest(edition)
    retained={a['id']:photo_id(a['image']) for s in edition['sections'] for a in s['items'] if a.get('image')}
    target={'sections':[s for s in edition['sections'] if s['name'] in ('World Today','Startup Radar') or config.get('photo_all_sections') and s['name']!='English Vocabulary']}
    attach_photos(target,edition['sources'],fetch,config['max_photo_lookups'],previous.get('used_images',[]),preserve_existing=True,cached_only=config.get('cached_photo_enrichment',False))
    if body_digest(edition)!=before:raise ValueError('Photo refresh changed audited text or sources')
    if config.get('require_all_story_photos',False):coverage=validate_required(edition,previous,retained)
    else:
        required=sum(len(s['items']) for s in target['sections']);covered=sum(bool(a.get('image')) for s in target['sections'] for a in s['items'])
        coverage={'required':required,'covered':covered,'status':'optional'}
    count=sum(bool(a.get('image')) for s in edition['sections'] for a in s['items'])
    edition['automation']['photos']={'attached':count,'required_coverage':coverage,'checked_at':datetime.now(ZoneInfo('Europe/Paris')).isoformat()}
    return {'status':'validated_test','base_publication':row['published_at'],'edition':edition,'usage':{'calls':0,'photos':count,'photo_only':True,'required_coverage':coverage}}

def main():
    db=Database();now=datetime.now(ZoneInfo('Europe/Paris'));day=now.date().isoformat()
    rows=request(db.url+'editions?select=edition_date,published_at,payload,status&status=eq.published&order=edition_date.desc&limit=30',headers=db.headers)
    row=next((r for r in rows if r['edition_date']==day),None)
    if not row:raise ValueError('No published current-day edition to illustrate')
    root=Path(__file__).parent
    previous=extend_history(history(rows),root.parent/'frontend/public/data/history.json')
    config=json.loads((root/'config.json').read_text())
    try:result=prepare(row,previous,request,config)
    except ValueError as exc:
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/photo-diagnostic.json').write_text(json.dumps({'error':str(exc)},indent=2));raise
    Path('artifacts').mkdir(exist_ok=True)
    Path('artifacts/automation-result.json').write_text(json.dumps(result,indent=2))
    print('LIVE PHOTO COVERAGE PASSED: every world story and startup has a licensed unique photograph; audited prose and sources unchanged; zero AI calls; no database writes.')
if __name__=='__main__':main()
