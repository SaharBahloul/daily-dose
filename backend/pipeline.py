"""One shared generation; standard library only. Never called by the browser."""
import argparse, email.utils, hashlib, html, json, os, re, sys, urllib.request, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parent
SECTIONS = ['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']
def request(url, data=None, headers=None, method=None, timeout=45):
    req=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json',**(headers or {})},method=method)
    with urllib.request.urlopen(req,timeout=timeout) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000: raise ValueError('Response too large')
        return json.loads(raw) if 'json' in response.headers.get('Content-Type','') else raw

def collect(config, now):
    evidence=[]; seen=set()
    for source in config['sources']:
        if not source.get('approved') or not source.get('permission_note'): continue
        if not source['url'].startswith('https://'): raise ValueError('HTTPS feeds only')
        try:
            raw=request(source['url'],headers={'User-Agent':'DailyDose/0.1 authorized-feed-reader'})
            feed=ET.fromstring(raw)
        except Exception as exc:
            print('Feed unavailable: '+source['publisher']+' ('+type(exc).__name__+')',file=sys.stderr)
            continue
        entries=feed.findall('.//item')+feed.findall('.//{http://www.w3.org/2005/Atom}entry')
        for item in entries[:40]:
            def val(rss,atom): return item.findtext(rss) or item.findtext('{http://www.w3.org/2005/Atom}'+atom) or ''
            link=val('link','id'); atomlink=item.find('{http://www.w3.org/2005/Atom}link')
            if atomlink is not None: link=atomlink.get('href','')
            title=val('title','title').strip(); stamp=val('pubDate','published') or val('date','updated')
            try:
                try: date=email.utils.parsedate_to_datetime(stamp)
                except (ValueError,TypeError): date=datetime.fromisoformat(stamp.replace('Z','+00:00'))
                if date.tzinfo is None: continue
            except (ValueError,TypeError): continue
            if not now-timedelta(days=7)<=date<=now: continue
            key=re.sub(r'\W+','',title.lower())
            if key in seen or link in seen or not link.startswith('https://'): continue
            # Only permitted feed text; never infer an article from its headline.
            text=html.unescape(re.sub('<[^>]*>',' ',val('description','summary'))).strip()[:4000]
            if len(text)<100: continue
            seen.update([key,link])
            evidence.append(dict(id=hashlib.sha256(link.encode()).hexdigest()[:20],publisher=source['publisher'],url=link,published_at=date.isoformat(),title=title,text=text,primary=source.get('primary',False),score=sum(config['weights'].get(k,0)*source.get(k,0) for k in ['reliability','importance','education'])+config['weights']['freshness']*max(0,1-(now-date).total_seconds()/604800)+config['weights']['originality']))
    return sorted(evidence,key=lambda x:x['score'],reverse=True)

def validate(edition, evidence, day, minimum=5):
    if edition.get('edition_date')!=day: raise ValueError('Wrong edition date')
    sections=edition.get('sections',[])
    if [s.get('name') for s in sections]!=SECTIONS: raise ValueError('Section order')
    sources={s['id']:s for s in evidence}; ids=set(); count=0
    for section in sections:
        if not isinstance(section.get('items'),list): raise ValueError('Invalid items')
        for item in section['items']:
            for field in ['id','category','headline','summary','why_it_matters']:
                if not isinstance(item.get(field),str) or not item[field].strip(): raise ValueError('Missing '+field)
            if item['id'] in ids or not re.fullmatch('[a-zA-Z0-9_-]{1,80}',item['id']): raise ValueError('Duplicate/invalid ID')
            ids.add(item['id']); count+=1
            # Model output cannot select remote photos or assert image licensing.
            item.pop('image',None)
            refs=item.get('source_ids',[])
            if not refs or any(s not in sources for s in refs): raise ValueError('Unknown source')
            reviewed_photos=json.loads((ROOT/'article-photos.json').read_text())
            photo=next((reviewed_photos[sources[r]['url']] for r in refs if sources[r]['url'] in reviewed_photos),None)
            if photo: item['image']=photo
            quotes=item.get('evidence_quotes',[])
            if not quotes or set(refs)!={q.get('source_id') for q in quotes}: raise ValueError('Evidence missing')
            for q in quotes:
                if not q.get('quote') or q['quote'] not in sources[q['source_id']]['text']: raise ValueError('Unsupported quote')
            if section['name'] in ['World Today','Startup Radar']:
                window=2 if section['name']=='World Today' else 7
                for ref in refs:
                    age=(datetime.fromisoformat(day).date()-datetime.fromisoformat(sources[ref]['published_at']).astimezone(ZoneInfo('Europe/Paris')).date()).days
                    if not 0<=age<window: raise ValueError('Stale evidence')
            event=item.get('event_date')
            if event and datetime.fromisoformat(event).date()>datetime.fromisoformat(day).date(): raise ValueError('Future event')
            if section['name']=='Real Earnings' and not any(sources[r]['primary'] for r in refs): raise ValueError('Earnings need primary evidence')
            text=' '.join(str(item.get(f,'')) for f in ['headline','summary','context','why_it_matters'])
            corpus=' '.join(sources[r]['text'] for r in refs)
            if any(number not in corpus for number in re.findall(r'\d+(?:[.,]\d+)*',text)): raise ValueError('Numeric claim absent from evidence')
    if len(sections[-1]['items'])!=2: raise ValueError('Exactly two sourced facts required')
    if count<minimum: raise ValueError('Insufficient evidence')
    # Structural checks do not prove semantic entailment; publication requires review.
    edition['sources']=[{k:s[k] for k in ['id','publisher','url','published_at']} for s in evidence if s['id'] in {r for section in sections for item in section['items'] for r in item['source_ids']}]
    return edition

class Database:
    def __init__(self):
        self.url=os.environ['SUPABASE_URL'].rstrip('/')+'/rest/v1/'
        key=os.environ['SUPABASE_SERVICE_ROLE_KEY']; self.headers={'apikey':key,'Authorization':'Bearer '+key}
    def rpc(self,name,data): return request(self.url+'rpc/'+name,data,self.headers)

def generate(evidence,day,config,previous):
    provider=os.environ['AI_PROVIDER']; model=os.environ['AI_MODEL']; key=os.environ['AI_API_KEY']
    if not model or config['max_calls']!=1 or config['max_retries']!=0: raise ValueError('MVP permits one call, no automatic retries')
    prompt=(ROOT/'prompt.txt').read_text()+'\nDate: '+day+'\nPrevious headlines: '+json.dumps(previous)+'\nEvidence: '+json.dumps(evidence)
    if len(prompt)>config['max_input_chars']: raise ValueError('Input budget exceeded')
    if provider=='groq':
        data=request('https://api.groq.com/openai/v1/chat/completions',{'model':model,'messages':[{'role':'user','content':prompt}],'response_format':{'type':'json_object'},'max_tokens':config['max_output_tokens']},{'Authorization':'Bearer '+key})
        return json.loads(data['choices'][0]['message']['content']),data.get('usage',{})
    if provider=='gemini':
        if not re.fullmatch(r'[a-zA-Z0-9._-]+',model): raise ValueError('Invalid model')
        data=request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',{'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json','maxOutputTokens':config['max_output_tokens']}},{'x-goog-api-key':key},timeout=180)
        return json.loads(data['candidates'][0]['content']['parts'][0]['text']),data.get('usageMetadata',{})
    raise ValueError('Unsupported provider; no fallback')

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--publish-global-reviewed',action='store_true',help='Publish the checked-in researched global edition'); parser.add_argument('--publish-first-reviewed',action='store_true',help='Validate and publish the checked-in first editorial edition without AI calls'); parser.add_argument('--retry-failed',action='store_true',help='Clear only a failed date claim before retry'); parser.add_argument('--collect-only',action='store_true',help='Check approved feeds without database access or AI calls'); parser.add_argument('--publish',help='Review and publish an existing draft date; never generates'); args=parser.parse_args()
    if args.collect_only:
        config=json.loads((ROOT/'config.json').read_text())
        evidence=collect(config,datetime.now(timezone.utc))
        for source in config['sources']:
            print(source['publisher']+': '+str(sum(e['publisher']==source['publisher'] for e in evidence))+' fresh usable items')
        print('Total evidence items: '+str(len(evidence)))
        if not evidence: raise SystemExit(1)
        return
    db=Database()
    if args.publish_first_reviewed or args.publish_global_reviewed:
        reviewed=json.loads((ROOT/('global-edition-review.json' if args.publish_global_reviewed else 'first-edition-review.json')).read_text())
        day=reviewed['edition']['edition_date']; token=str(uuid.uuid4())
        edition=validate(reviewed['edition'],reviewed['evidence'],day)
        request(db.url+'generation_logs?edition_date=eq.'+day+'&status=eq.failed',headers=db.headers,method='DELETE')
        if not db.rpc('claim_generation',{'p_day':day,'p_token':token}): raise SystemExit('Existing edition or active claim; no overwrite')
        db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':{},'p_provider':'editorial','p_model':'human-reviewed-source-evidence'})
        db.rpc('publish_reviewed_edition',{'p_day':day})
        print('Reviewed edition published: '+day)
        return
    if args.publish:
        datetime.fromisoformat(args.publish); db.rpc('publish_reviewed_edition',{'p_day':args.publish}); print('Reviewed draft published'); return
    day=datetime.now(ZoneInfo('Europe/Paris')).date().isoformat(); token=str(uuid.uuid4())
    if args.retry_failed:
        request(db.url+'generation_logs?edition_date=eq.'+day+'&status=eq.failed',headers=db.headers,method='DELETE')
    if not db.rpc('claim_generation',{'p_day':day,'p_token':token}):
        rows=request(db.url+'editions?edition_date=eq.'+day+'&select=payload,status',headers=db.headers)
        if rows:
            Path('artifacts').mkdir(exist_ok=True)
            Path('artifacts/edition.json').write_text(json.dumps(rows[0],indent=2))
            print('Existing edition exported for review; status: '+rows[0]['status'])
        else: raise SystemExit('Generation slot still reserved; no draft exists')
        return
    try:
        config=json.loads((ROOT/'config.json').read_text()); now=datetime.now(timezone.utc)
        evidence=collect(config,now)[:18]
        if not evidence: raise ValueError('No approved, fresh evidence; previous edition preserved')
        previous=db.rpc('recent_headlines',{})
        # Trim deterministically before the single model request.
        while evidence and len(json.dumps(evidence))+len(json.dumps(previous))+len((ROOT/'prompt.txt').read_text())+200>config['max_input_chars']: evidence.pop()
        if not evidence: raise ValueError('Evidence exceeds budget')
        edition,usage=generate(evidence,day,config,previous)
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/review.json').write_text(json.dumps({'edition':edition,'evidence':evidence},indent=2))
        validate(edition,evidence,day,config['minimum_articles'])
        db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':usage,'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/edition.json').write_text(json.dumps({'status':'draft','payload':edition},indent=2))
        print('Validated draft saved. Editorial review required; public edition unchanged.')
    except Exception as exc:
        # Do not log request URLs, raw provider bodies, evidence or secrets.
        db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':type(exc).__name__})
        print('Generation failed ('+type(exc).__name__+'): '+(str(exc) if isinstance(exc,ValueError) else str(getattr(exc,'code','request failed')))+'; previous edition preserved',file=sys.stderr); raise SystemExit(1)
if __name__=='__main__': main()
