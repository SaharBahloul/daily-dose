"""One shared generation; standard library only. Never called by the browser."""
import argparse, email.utils, hashlib, html, json, os, re, sys, time, urllib.request, urllib.error, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET
ROOT = Path(__file__).resolve().parent
SECTIONS = ['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']
def request(url, data=None, headers=None, method=None, timeout=45):
    from backend.network import check_destination,SafeRedirects
    check_destination(url)
    req=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json',**(headers or {})},method=method)
    with urllib.request.build_opener(SafeRedirects()).open(req,timeout=timeout) as response:
        raw=response.read(2_000_001)
        if len(raw)>2_000_000: raise ValueError('Response too large')
        return json.loads(raw) if raw and ('json' in response.headers.get('Content-Type','') or raw.lstrip()[:1] in (b'{',b'[')) else raw

def collect(config, now):
    from backend.retrieval import collect_sources
    return collect_sources(config,now,request)

def numeric_tokens(text):
    # Q1 and “first quarter” express the same period. Normalize that precise
    # notation without admitting arbitrary numeric substrings or new figures.
    for ordinal,n in [('first','1'),('second','2'),('third','3'),('fourth','4')]:
        text=re.sub(r'\b'+ordinal+r'\s+quarter\b','Q'+n,text,flags=re.I)
    words='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
    for n,word in enumerate(words):
        text=re.sub(r'\b'+word+r'\b',str(n),text,flags=re.I)
    ordinals='first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth'.split()
    for n,word in enumerate(ordinals,1):
        text=re.sub(r'\b'+word+r'\b',str(n),text,flags=re.I)
    return {n.replace(',','') for n in re.findall(r'\d+(?:[.,]\d+)*',text)}

def validate(edition, evidence, day, minimum=5, _article_only=False, minimum_facts=2):
    if not isinstance(edition,dict):raise ValueError('AI edition is not a JSON object')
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
                if not q.get('quote') or q['quote'] not in sources[q['source_id']]['text']: raise ValueError('Unsupported quote for '+item['id']+' from '+q.get('source_id','unknown'))
            if section['name'] in ['World Today','Startup Radar']:
                window=2 if section['name']=='World Today' else 7
                ages=[(datetime.fromisoformat(day).date()-datetime.fromisoformat(sources[ref]['published_at']).astimezone(ZoneInfo('Europe/Paris')).date()).days for ref in refs]
                if any(age<0 for age in ages) or not any(age<window for age in ages):raise ValueError('Stale evidence for '+item['id']+'; current-event evidence must be within '+str(window)+' calendar dates')
            event=item.get('event_date')
            if isinstance(event,str) and re.fullmatch(r'\d{4}',event):
                # Historical references often give only a year. Preserve that
                # precision rather than inventing a January 1 event date.
                if int(event)>int(day[:4]):raise ValueError('Future event')
                year_evidence=' '.join(sources[r].get('title','')+' '+sources[r]['text'] for r in refs)
                if event not in numeric_tokens(year_evidence):raise ValueError('Unsupported event year')
                item['event_year']=int(event);item['event_date']=None;event=None
            if event and datetime.fromisoformat(event).date()>datetime.fromisoformat(day).date(): raise ValueError('Future event')
            if section['name']=='Real Earnings' and not any(sources[r]['primary'] for r in refs): raise ValueError('Earnings need primary evidence')
            text=' '.join(str(item.get(f,'')) for f in ['headline','summary','context','why_it_matters'])
            # Feed headlines are retrieved evidence too; do not reject a year
            # present there merely because a short RSS summary omits it.
            corpus=' '.join(sources[r].get('title','')+' '+sources[r]['text'] for r in refs)
            for number in re.findall(r'\d+(?:[.,]\d+)*',text):
                if number.replace(',','') not in numeric_tokens(corpus): raise ValueError('Numeric claim '+number+' absent from evidence for '+item['id'])
    if not _article_only and not minimum_facts<=len(sections[-1]['items'])<=2: raise ValueError('Exactly two sourced facts required')
    if count<minimum: raise ValueError('Insufficient evidence')
    # Structural checks do not prove semantic entailment; publication requires review.
    edition['sources']=[{k:s[k] for k in ['id','publisher','url','published_at']} for s in evidence if s['id'] in {r for section in sections for item in section['items'] for r in item['source_ids']}]
    return edition

class Database:
    def __init__(self):
        self.url=os.environ['SUPABASE_URL'].rstrip('/')+'/rest/v1/'
        key=os.environ['SUPABASE_SERVICE_ROLE_KEY']; self.headers={'apikey':key,'Authorization':'Bearer '+key}
    def rpc(self,name,data):
        try:return request(self.url+'rpc/'+name,data,self.headers)
        except urllib.error.HTTPError as exc:
            try:
                error=json.loads(exc.read(4096));message=str(error.get('code',''))+': '+str(error.get('message','Database request failed'))
            except Exception:message='Database request failed'
            for key in ['SUPABASE_SERVICE_ROLE_KEY','AI_API_KEY']:
                if os.environ.get(key):message=message.replace(os.environ[key],'[redacted]')
            raise RuntimeError('Database '+name+' HTTP '+str(exc.code)+' — '+message[:500]) from None

_model_call_count=0

def model_request(url,data,headers,config):
    global _model_call_count
    for attempt in range(config.get('max_retries',0)+1):
        if _model_call_count>=config['max_calls']:raise ValueError('Per-run AI request cap reached')
        _model_call_count+=1
        try:return request(url,data,headers,timeout=config.get('request_timeout_seconds',180))
        except urllib.error.HTTPError as exc:
            if exc.code not in (502,503,504) or attempt>=config.get('max_retries',0):
                if exc.code==400:
                    try:
                        detail=json.loads(exc.read()).get('error',{}).get('message','')
                        for key in ['AI_API_KEY','SUPABASE_SERVICE_ROLE_KEY']:
                            secret=os.environ.get(key,'')
                            if secret:detail=detail.replace(secret,'[redacted]')
                        print('AI request validation error: '+detail[:300],file=sys.stderr)
                    except Exception:pass
                raise
            print('AI service temporarily unavailable; one bounded retry',file=sys.stderr)
            delay=exc.headers.get('Retry-After','20') if exc.headers else '20'
            try:delay=min(60,max(2,int(delay)))
            except (TypeError,ValueError):delay=20
            time.sleep(delay)

def generate(evidence,day,config,previous,extra_prompt=""):
    provider=os.environ['AI_PROVIDER']; model=os.environ['AI_MODEL']; key=os.environ['AI_API_KEY']
    print(('Evidence audit' if extra_prompt else 'Shared edition generation')+' starting with '+model,flush=True)
    if not model or not 1<=config['max_calls']<=4 or config['max_retries'] not in (0,1): raise ValueError('AI budget must be at most four requests with one transient-error retry')
    from backend.schema import with_evidence,resolve_quotes,prepare_evidence
    prepare_evidence(evidence)
    response_schema=with_evidence(evidence) if provider=='gemini' else None
    from backend.freshness import prompt_history
    prompt=(ROOT/'prompt.txt').read_text()+'\nDate: '+day+'\nPrevious headlines: '+json.dumps(prompt_history(previous),ensure_ascii=False)+'\nEvidence: '+json.dumps(evidence,ensure_ascii=False)+'\n'+extra_prompt
    if response_schema:
        prompt+='\nSTRUCTURED OUTPUT FORMAT: Follow the provided JSON schema. sections is an OBJECT with the seven canonical section names as keys, each mapped directly to its article array. Do not output name/items wrappers. Include nonempty evidence_quotes for every article, selecting source_id and quote_index. Do not output a separate source_ids list; Python derives it from those citations. Every headline, summary, category, id and why_it_matters must be nonempty. Other irrelevant string fields can be empty.'
    if len(prompt)>config['max_input_chars']: raise ValueError('Input budget exceeded')
    if provider=='groq':
        data=model_request('https://api.groq.com/openai/v1/chat/completions',{'model':model,'messages':[{'role':'user','content':prompt}],'response_format':{'type':'json_object'},'max_tokens':config['max_output_tokens']},{'Authorization':'Bearer '+key},config)
        return resolve_quotes(json.loads(data['choices'][0]['message']['content']),evidence,isolate_invalid=True),data.get('usage',{})
    if provider=='gemini':
        from backend.schema import EDITION
        if not re.fullmatch(r'[a-zA-Z0-9._-]+',model): raise ValueError('Invalid model')
        data=model_request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',{'contents':[{'parts':[{'text':prompt}]}],'generationConfig':{'responseMimeType':'application/json','responseJsonSchema':response_schema,'maxOutputTokens':config['max_output_tokens'],**({'thinkingConfig':{'thinkingLevel':config.get('thinking_level','LOW')}} if re.match(r'gemini-[3-9]',model) else {})}},{'x-goog-api-key':key},config)
        if isinstance(data,(bytes,str)):data=json.loads(data)
        if not isinstance(data,dict):raise ValueError('Invalid provider response object')
        candidate=data.get('candidates',[{}])[0]
        if candidate.get('finishReason') not in (None,'STOP'): raise ValueError('AI response incomplete: '+str(candidate.get('finishReason')))
        return resolve_quotes(json.loads(''.join(p.get('text','') for p in candidate.get('content',{}).get('parts',[]) if not p.get('thought'))),evidence,isolate_invalid=True),data.get('usageMetadata',{})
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
        from backend.photos import validate_required
        validate_required(edition,fetch=request)
        request(db.url+'generation_logs?edition_date=eq.'+day+'&status=eq.failed',headers=db.headers,method='DELETE')
        if not db.rpc('claim_generation',{'p_day':day,'p_token':token}): raise SystemExit('Existing edition or active claim; no overwrite')
        db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':{},'p_provider':'editorial','p_model':'human-reviewed-source-evidence'})
        db.rpc('publish_reviewed_edition',{'p_day':day})
        print('Reviewed edition published: '+day)
        return
    if args.publish:
        datetime.fromisoformat(args.publish)
        from backend.photos import validate_required
        rows=request(db.url+'editions?edition_date=eq.'+args.publish+'&status=eq.draft&select=payload',headers=db.headers)
        if not rows:raise ValueError('No reviewed draft to publish')
        validate_required(rows[0]['payload'],fetch=request)
        db.rpc('publish_reviewed_edition',{'p_day':args.publish}); print('Reviewed draft published'); return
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
