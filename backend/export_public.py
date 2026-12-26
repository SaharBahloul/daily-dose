"""Build public-only CDN snapshots once, instead of querying the DB per reader."""
import hashlib,json,os
from pathlib import Path
from backend.pipeline import Database,request
from backend.schema import validate_storage_text

ARTICLE_FIELDS={'id','headline','category','summary','context','why_it_matters','event_date','event_year','source_ids','term','translation','example','usage_context','synonyms','common_mistake','image'}
SOURCE_FIELDS={'id','publisher','url','published_at','author','license','license_url','title','date_kind','kind','discovered_via','source_type','source_scope'}
IMAGE_FIELDS={'url','alt','credit','source_url','license','caption','license_url'}

def public_source(source):
    from backend.public_platforms import social_reference
    out={k:v for k,v in source.items() if k in SOURCE_FIELDS}
    refs=source.get('platform_references',[])
    if isinstance(refs,list):
        cleaned=[]
        for ref in refs[:6]:
            candidate=social_reference(ref.get('url')) if isinstance(ref,dict) else None
            if candidate and candidate not in cleaned:cleaned.append(candidate)
        if cleaned:out['platform_references']=cleaned
    return out

def public_edition(row):
    if row.get('status')!='published':raise ValueError('Refusing to export an unpublished edition')
    payload=row['payload'];sections=[]
    for section in payload['sections']:
        items=[]
        for article in section['items']:
            a={k:v for k,v in article.items() if k in ARTICLE_FIELDS}
            if a.get('image'):a['image']={k:v for k,v in a['image'].items() if k in IMAGE_FIELDS}
            items.append(a)
        sections.append({'name':section['name'],'updated_at':section.get('updated_at',row['published_at']),'items':items})
    result={'edition_date':row['edition_date'],'published_at':row['published_at'],'payload':{'sections':sections,'sources':[public_source(s) for s in payload.get('sources',[])]}}
    validate_storage_text(result)
    return result

def build_snapshots(rows,corrections,destination):
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    prior={}
    if (destination/'index.json').exists():prior=json.loads((destination/'index.json').read_text())
    prior_history=json.loads((destination/'history.json').read_text()) if (destination/'history.json').exists() else {}
    public=[public_edition(r) for r in rows];public.sort(key=lambda r:r['edition_date'],reverse=True)
    if not public:raise ValueError('No published edition; existing CDN snapshots are retained')
    def write(path,value,versioned=False):
        content=json.dumps(value,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
        if len(content)>20_000_000:raise ValueError('Snapshot exceeds safe Pages asset size')
        if versioned:path=path.replace('.json','.'+hashlib.sha256(content).hexdigest()[:16]+'.json')
        p=destination/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content+b'\n');return '/data/'+path
    index={'version':1,'editions':[],'vocabulary':[]};years={}
    for row in public:
        path=write('editions/'+row['edition_date']+'.json',row,True)
        index['editions'].append({'edition_date':row['edition_date'],'published_at':row['published_at'],'path':path})
        words=next((s for s in row['payload']['sections'] if s['name']=='English Vocabulary'),None)
        if words:
            refs={r for a in words['items'] for r in a.get('source_ids',[])}
            years.setdefault(row['edition_date'][:4],[]).append({**row,'payload':{'sections':[words],'sources':[s for s in row['payload']['sources'] if s['id'] in refs]}})
    for year,entries in sorted(years.items(),reverse=True):index['vocabulary'].append({'year':year,'path':write('vocabulary/'+year+'.json',entries,True)})
    corrections=list(corrections)
    for row in rows:
        if row.get('status')=='published':
            corrections.extend({**c,'edition_date':row['edition_date']} for c in row['payload'].get('editorial_corrections',[]))
    dates={r['edition_date'] for r in public}
    safe_corrections=[{k:v for k,v in c.items() if k in {'edition_date','explanation','source_url','created_at'}} for c in corrections if c.get('edition_date') in dates]
    index['corrections']=write('corrections.json',safe_corrections,True)
    index['latest']=index['editions'][0]
    from backend.freshness import history,term_keys,canonical_url,photo_id
    from datetime import date,timedelta
    h=history(rows);latest=date.fromisoformat(public[0]['edition_date']);images=dict(prior_history.get('recent_images',{}));startups=list(prior_history.get('recent_startups',[]))
    for row in public:
        sources={s['id']:s for s in row['payload']['sources']}
        for section in row['payload']['sections']:
            for article in section['items']:
                if article.get('image'):images[photo_id(article['image'])]=max(images.get(photo_id(article['image']),''),row['edition_date'])
                if section['name']=='Startup Radar':startups.extend({'url':canonical_url(sources[r]['url']),'date':row['edition_date']} for r in article['source_ids'] if r in sources)
    history_data={'all_term_keys':sorted(set(prior_history.get('all_term_keys',[]))|{key for term in h['terms'] for key in term_keys(term)}),'all_fact_urls':sorted(set(prior_history.get('all_fact_urls',[]))|set(h['fact_urls'])),'recent_images':{key:day for key,day in images.items() if day>=(latest-timedelta(days=30)).isoformat()},'recent_startups':[json.loads(s) for s in sorted({json.dumps(item,sort_keys=True) for item in startups if item['date']>=(latest-timedelta(days=7)).isoformat()})]}
    write('history.json',history_data)
    write('latest.json',public[0]);write('index.json',index)
    # Keep only referenced immutable snapshots. Git history retains old deploys;
    # clients already using older URLs can continue from their browser cache.
    keep={i['path'].removeprefix('/data/') for i in index['editions']+index['vocabulary']}|{index['corrections'].removeprefix('/data/'),'index.json','latest.json','history.json'}
    keep.update(i['path'].removeprefix('/data/') for i in prior.get('editions',[])+prior.get('vocabulary',[]))
    if prior.get('corrections'):keep.add(prior['corrections'].removeprefix('/data/'))
    for p in destination.rglob('*.json'):
        if p.relative_to(destination).as_posix() not in keep:p.unlink()
    return index

def main():
    db=Database();rows=[];corrections=[]
    # Prefer the same public read-only role as any public client. A server key
    # is not needed to export public data, and private tables are unreachable.
    headers={'apikey':os.environ['SUPABASE_PUBLIC_KEY']} if os.environ.get('SUPABASE_PUBLIC_KEY') else db.headers
    for offset in range(0,20000,10):
        page=request(db.url+'editions?status=eq.published&select=edition_date,published_at,status,payload&order=edition_date.desc&limit=10&offset='+str(offset),headers=headers)
        rows.extend(page)
        if len(page)<10:break
    else:raise ValueError('Archive reached free Pages file budget; review retention before exporting')
    for offset in range(0,20000,100):
        page=request(db.url+'corrections?select=edition_date,explanation,source_url,created_at&order=created_at&limit=100&offset='+str(offset),headers=headers)
        corrections.extend(page)
        if len(page)<100:break
    from datetime import datetime
    from backend.schedule_gate import PARIS
    from backend.publication_state import current_publication
    now=datetime.now(PARIS)
    current=next((r for r in rows if r['edition_date']==now.date().isoformat()),None)
    if not current or not current_publication(current,now):
        raise ValueError('EXPORT DEFERRED: no complete validated current Paris-day publication; previous CDN files retained, later recovery required')
    index=build_snapshots(rows,corrections,Path('frontend/public/data'))
    print('CDN EXPORT PASSED: '+str(len(index['editions']))+' published editions; latest '+index['latest']['edition_date']+'. No private records or credentials exported.')
if __name__=='__main__':main()
