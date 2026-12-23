"""Apply source-checked corrections to an exact published revision, preserving history."""
import copy,json,uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.media_review import body_digest
from backend.retrieval import safe_url
from backend.freshness import section_fingerprint
from backend.schema import validate_storage_text

TEXT_FIELDS={'headline','summary','context','why_it_matters'}

def apply_review(edition,review,now):
    if edition['edition_date']!=review['edition_date'] or body_digest(edition)!=review['body_digest']:raise ValueError('Editorial review does not match the published content')
    result=copy.deepcopy(edition);articles={a['id']:a for s in result['sections'] for a in s['items']};changed=set();seen=set()
    sources={s['id']:s for s in result['sources']}
    for update in review.get('source_updates',[]):
        sid=update['id'];fields=update['fields']
        if sid not in sources or not fields or set(fields)-{'url','title'} or any(not isinstance(v,str) or not v.strip() or len(v)>4096 for v in fields.values()):raise ValueError('Invalid reviewed source correction')
        if 'url' in fields:
            from urllib.parse import urlsplit
            if not safe_url(fields['url']) or urlsplit(fields['url']).hostname!=urlsplit(sources[sid]['url']).hostname:raise ValueError('Source correction must stay on its original public publisher')
        sources[sid].update(fields)
        changed.update(a['id'] for a in articles.values() if sid in a['source_ids'])
    for update in review['edits']:
        aid=update['id'];fields=update['fields']
        if aid not in articles or aid in seen or not fields or set(fields)-TEXT_FIELDS or not update.get('reason'):raise ValueError('Invalid reviewed text correction')
        if any(not isinstance(value,str) or not value.strip() or len(value)>6000 for value in fields.values()):raise ValueError('Invalid corrected prose')
        articles[aid].update(fields);seen.add(aid);changed.add(aid)
    if not changed:raise ValueError('No editorial corrections to publish')
    stamp=now.isoformat()
    for section in result['sections']:
        if any(a['id'] in changed for a in section['items']):
            section['updated_at']=stamp;section['content_fingerprint']=section_fingerprint(section,result['sources'])
    result['automation']['editorial_review']={'reviewed_at':stamp,'method':'AI-assistant source review; no fresh model generation','corrected_articles':sorted(changed)}
    notice=review['notice']
    if not isinstance(notice.get('explanation'),str) or not notice['explanation'].strip() or len(notice['explanation'])>2000 or not safe_url(notice['source_url']):raise ValueError('Invalid public correction reference')
    result.setdefault('editorial_corrections',[]).append({'created_at':stamp,'explanation':notice['explanation'],'source_url':notice['source_url']})
    validate_storage_text(result)
    return result

def main():
    from backend.pipeline import Database,request
    review=json.loads((Path(__file__).parent/'editorial-review.json').read_text());now=datetime.now(ZoneInfo('Europe/Paris'));day=now.date().isoformat()
    if day!=review['edition_date']:raise ValueError('Corrections must target the current Paris edition')
    db=Database();rows=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload,published_at',headers=db.headers)
    if not rows or rows[0]['published_at']!=review['expected_published_at']:raise ValueError('Published revision changed; correction review must be renewed')
    edition=apply_review(rows[0]['payload'],review,now);token=str(uuid.uuid4())
    from backend.photos import validate_required
    validate_required(edition,fetch=request)
    if not db.rpc('claim_refresh',{'p_day':day,'p_token':token}):raise ValueError('Another publication is running')
    try:
        db.rpc('publish_refresh',{'p_day':day,'p_token':token,'p_expected_published_at':rows[0]['published_at'],'p_payload':edition,'p_usage':{'calls':0,'editorial_corrections':len(review['edits'])},'p_provider':'editorial-review','p_model':'source-check-no-generation'})
    except Exception:
        db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':'Editorial correction failed; previous revision retained'});raise
    actual=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload',headers=db.headers)
    if not actual or actual[0]['payload']!=edition:raise ValueError('Published correction verification failed')
    print('EDITORIAL CORRECTIONS PUBLISHED: exact prior revision retained; text/source corrections verified; photos unchanged; no new AI calls.')
if __name__=='__main__':main()
