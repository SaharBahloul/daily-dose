"""Add available cached, licensed photos later; never hold back daily text."""
import json,uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.pipeline import Database,request
from backend.freshness import history,extend_history,photo_id
from backend.refresh_photos import prepare

def image_map(edition):
    return {a['id']:photo_id(a['image']) for s in edition['sections'] for a in s['items'] if a.get('image')}

def main():
    root=Path(__file__).parent;now=datetime.now(ZoneInfo('Europe/Paris'));day=now.date().isoformat();db=Database()
    rows=request(db.url+'editions?select=edition_date,published_at,payload,status&status=eq.published&order=edition_date.desc&limit=30',headers=db.headers)
    current=next((r for r in rows if r['edition_date']==day),None)
    if not current:print('No current edition yet; optional photos skipped. Text publication has priority.');return
    config=json.loads((root/'config.json').read_text());config.update(cached_photo_enrichment=False,require_all_story_photos=False,photo_all_sections=True)
    previous=extend_history(history(rows),root.parent/'frontend/public/data/history.json')
    result=prepare(current,previous,request,config);edition=result['edition']
    if image_map(edition)==image_map(current['payload']):print('No additional photos available; published text remains online.');return
    token=str(uuid.uuid4())
    if not db.rpc('claim_refresh',{'p_day':day,'p_token':token}):print('Another publication is active; photos skipped.');return
    try:
        db.rpc('publish_refresh',{'p_day':day,'p_token':token,'p_expected_published_at':current['published_at'],'p_payload':edition,'p_usage':result['usage'],'p_provider':'optional-photos','p_model':'no-ai'})
    except Exception:
        db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':'Optional enrichment skipped; published text retained'});raise
    actual=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload',headers=db.headers)
    if not actual or actual[0]['payload']!=edition:raise ValueError('Optional photo update could not be verified')
    print('OPTIONAL PHOTOS ADDED: '+str(len(image_map(edition)))+' placements; audited text unchanged; zero AI calls.')
if __name__=='__main__':main()
