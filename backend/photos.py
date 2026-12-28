"""Bounded free-photo search and mandatory world/startup image coverage."""
import copy,json,re,time,urllib.parse
from pathlib import Path
from backend.freshness import photo_id
from backend.retrieval import USER_AGENT,safe_url,openverse_photo,direct_subject_photo,licensed_photo

REQUIRED={'World Today','Startup Radar'}
ROOT=Path(__file__).parent
# Specific, evidence-triggered context subjects. These are search topics, not
# claims that a photograph depicts the named company's own product or premises.
CONTEXT=[
 (r'\bkyiv\b|\bzaporizhzhia\b',['kyiv city']),
 (r'\bpaktika\b',['paktika mountains']),
 (r'\braoni\b',['raoni metuktire']),
 (r'\bnikkolah\b',['sinterklaas']),
 (r'\bwinter storms?\b|\bstorm.*\b(?:travel|airport|flights?)\b',['new york airport snow']),
 (r'\bsap\b',['sap headquarters']),
 (r'\bmoneymoon\b|\bp2p lending\b|\bpeer.to.peer lending\b',['mobile banking']),
 (r'\bsecurity council\b',['United Nations Security Council chamber']),
 (r'\beuropean union\b|\beu and israel\b',['Berlaymont building']),
 (r'\bspain\b|\bspanish\b',['Congreso de los Diputados']),
 (r'\bun chief\b|\bsecretary.general\b',['United Nations headquarters']),
 (r'\bbenghazi\b',['Benghazi']),
 (r'\bbionic\b|\bprosthe(?:tic|sis)\b',['myoelectric hand','i-limb hand']),
 (r'\bfoodtech\b|\bdining\b|\brestaurant\b',['restaurant dining room']),
 (r'\btelemedicine\b|\bdigital health\b|\bmedical consultation\b',['telemedicine consultation']),
 (r'\beinride\b',['Einride']),
 (r'\bautonomous\b.*\b(?:truck|freight)\b',['autonomous truck']),
 (r'\bartificial intelligence\b|\bai\b|\bsoftware\b',['computer server racks']),
 (r'\brobotics\b|\brobot\b',['industrial robot']),
 (r'\bsolar\b',['photovoltaic power station']),
 (r'\bwind energy\b|\bwind farm\b',['wind turbine']),
 (r'\bbiotech\b|\bbiotechnology\b',['biotechnology laboratory']),
 (r'\bbeauty\b|\bcosmetic\b',['cosmetics']),
]

# City and landmark pages give a neutral place photograph for a country story.
PLACES=json.loads((ROOT/'photo-places.json').read_text())
PLACE_QUERIES={row['query'].casefold() for row in PLACES}
SECTORS=[
 (r'\bdata cent(?:er|re)s?\b',['Data center']),(r'\bcrowdlending\b|\breal estate\b|\bproperty\b',['Apartment building']),
 (r'\bdiabet|\binsulin\b',['Insulin pump']),(r'\bcancer\b|\boncolog|\btumou?r\b',['Medical laboratory']),
 (r'\bpayments?\b|\bpoint.of.sale\b',['Payment terminal']),(r'\bfintech\b|\blending\b|\bloans?\b|\bbank',['Mobile banking','Automated teller machine']),
 (r'\bcrypto|\bbitcoin\b',['Bitcoin']),(r'\bcyber|\bhack',['Computer keyboard']),(r'\bsemiconductor|\bchips?\b',['Integrated circuit']),
 (r'\bprotein',['Protein crystallization']),(r'\bdrone',['Unmanned aerial vehicle']),(r'\bsatellite|\brocket\b|\bspace\b',['Rocket launch']),
 (r'\belectric vehicle|\bev\b|\bscooter',['Charging station']),(r'\bbatter(?:y|ies)\b',['Lithium-ion battery']),
 (r'\blng\b|\bnatural gas\b',['LNG carrier']),(r'\bflood|\blandslide',['Flood']),(r'\belection|\bballot|\bvot(?:e|er|ers|ing)\b',['Ballot box']),
 (r'\bhospital|\bhealth system\b',['Hospital']),(r'\bvaccin',['Vaccination']),(r'\bagritech\b|\bfarm(?:er|ers|ing)?\b|\bagricultur',['Agriculture']),
 (r'\be.?commerce\b|\bdelivery\b',['Warehouse']),(r'\bclassroom|\buniversit|\beducators?\b|\bstudents?\b',['Lecture hall']),
 (r'\bvideo\b',['Professional video camera']),(r'\bjuniors?\b|\bworkplace\b|\bcareers?\b',['Coworking']),(r'\bstock exchange\b|\bipos?\b',['Stock exchange']),
]

def fallback_queries(article):
    """Neutral place or sector subjects, used only after the specific subject."""
    lead=str(article.get('headline',''));text=lead+' '+str(article.get('summary',''))
    def places(value):
        # “Russian strikes in Ukraine” is illustrated by where it happened.
        hits=[(not re.search(r'\b(?:in|near|across|inside|on)\s+(?:the\s+|northern\s+|southern\s+|eastern\s+|western\s+|south\s+|north\s+)*$',value[:m.start()],re.I),m.start(),row['query']) for row in PLACES for m in [re.search(row['pattern'],value,re.I)] if m]
        return [q for _,_,q in sorted(hits)][:1]
    place=places(lead) or places(text)
    sector=next((q for pattern,q in SECTORS if re.search(pattern,lead,re.I)),None) or next((q for pattern,q in SECTORS if re.search(pattern,text,re.I)),[])
    return place+sector if article.get('region') or not sector else sector+place

def queries(article,sources):
    text=' '.join(str(article.get(k,'')) for k in ('headline','summary','context','category')).lower()
    text+=' '+' '.join(sources[r].get('title','') for r in article.get('source_ids',[]) if r in sources).lower()
    explicit=[article.get('photo_query',''),article.get('photo_context_query','')]
    context=next((items for pattern,items in CONTEXT if re.search(pattern,text)),[])
    # A generic server room is the last resort, never the first choice.
    generic=[q for q in context if q=='computer server racks'];context=[q for q in context if q not in generic]
    # Headlines/funding figures are not visual subjects. Model queries are
    # bounded short noun phrases; the source audit checks their topic relevance.
    result=[]
    for query in explicit+context+fallback_queries(article)+(generic if not article.get('region') else []):
        if isinstance(query,str):
            query=query.strip()
            if 2<=len(query)<=80 and len(query.split())<=9 and not re.search(r'\b(chart|diagram|illustration|infographic|interface|rendering)\b',query,re.I) and query.casefold() not in {q.casefold() for q in result}:result.append(query)
    return result[:5]

# Photographs the owner does not want: remove an address here to allow it again.
REJECTED=set(json.loads((ROOT/'photo-rejected.json').read_text()))

def valid_photo(photo):
    return isinstance(photo,dict) and photo.get('source_url') not in REJECTED and safe_url(photo.get('url',''),('wikimedia.org',)) and safe_url(photo.get('source_url',''),('commons.wikimedia.org',)) and all(isinstance(photo.get(k),str) and photo[k].strip() for k in ('credit','caption','alt','license')) and (photo['license'].startswith('CC BY') or photo['license'] in ('CC0','Public domain')) and (photo['license']=='Public domain' or safe_url(photo.get('license_url','')))

def validate_required(edition,previous=None,retained=None,fetch=None):
    seen=set();missing=[];required=0;covered=0;old=set((previous or {}).get('used_images',[]));retained=retained or {}
    for section in edition['sections']:
        for article in section['items']:
            photo=article.get('image')
            if section['name'] in REQUIRED:
                required+=1
                if not valid_photo(photo):missing.append(article['id']);continue
                if fetch:fetch(photo['url'],headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10)
                covered+=1
            if not photo:continue
            key=photo_id(photo)
            if key in seen:raise ValueError('Duplicate photograph in edition: '+article['id'])
            if key in old and retained.get(article['id'])!=key:raise ValueError('Recently used photograph: '+article['id'])
            seen.add(key)
    if missing:raise ValueError('Every world news story and startup needs a licensed relevant photo; missing: '+', '.join(missing))
    return {'required':required,'covered':covered,'status':'complete','policy':'every-world-and-startup-v1'}

class SearchBudget:
    def __init__(self,fetch,limit,cooldowns=None):
        from datetime import datetime,timezone
        self.fetch=fetch;self.seconds=360;self.limit=min(limit,32);self.searches=0;self.started=time.monotonic();self.last=0;self.disabled=set();self.last_wiki=0;self.retried=set()
        for host,until in (cooldowns or {}).items():
            if datetime.fromisoformat(until.replace('Z','+00:00'))>datetime.now(timezone.utc):self.disabled.add(host)
    def __call__(self,url,**kwargs):
        host=urllib.parse.urlsplit(url).hostname
        if time.monotonic()-self.started>self.seconds:raise TimeoutError('Photo search time budget exhausted')
        if host in self.disabled:raise TimeoutError('Photo provider temporarily unavailable')
        if host in ('commons.wikimedia.org','en.wikipedia.org'):
            if self.last_wiki:time.sleep(max(0,2.5-(time.monotonic()-self.last_wiki)))
            self.last_wiki=time.monotonic()
        if host=='api.openverse.org':
            if self.searches>=self.limit:raise TimeoutError('Free image search budget exhausted')
            if self.last:time.sleep(max(0,3.2-(time.monotonic()-self.last)))
            self.searches+=1;self.last=time.monotonic()
        try:return self.fetch(url,**kwargs)
        except Exception as exc:
            if getattr(exc,'code',None)==429:
                retry=getattr(exc,'headers',{}).get('Retry-After','unspecified')
                try:delay=int(retry)
                except (ValueError,TypeError):delay=-1
                if 0<=delay<=30 and host not in self.retried and time.monotonic()-self.started+delay+1<self.seconds and (host!='api.openverse.org' or self.searches<self.limit):
                    self.retried.add(host);time.sleep(max(2,delay+1))
                    if host=='api.openverse.org':self.searches+=1;self.last=time.monotonic()
                    if host in ('commons.wikimedia.org','en.wikipedia.org'):self.last_wiki=time.monotonic()
                    try:return self.fetch(url,**kwargs)
                    except Exception as retry_error:
                        if getattr(retry_error,'code',None)==429:self.disabled.add(host)
                        raise
                self.disabled.add(host)
                print('Photo provider rate limited; stopping requests to '+host+' for this run. Retry-After: '+str(retry),flush=True)
            raise

def attach(edition,evidence,request,limit=32,used_images=None,preserve_existing=False,cached_only=False):
    settings=json.loads((ROOT/'config.json').read_text())
    fetch=SearchBudget(request,limit,settings.get('photo_provider_cooldowns'));avoid=set(used_images or []);sources={s['id']:s for s in evidence};direct={};cache={}
    manifest=json.loads((ROOT/'article-photos.json').read_text())
    library=json.loads((ROOT/'context-photo-library.json').read_text())
    required=[a for s in edition['sections'] if s['name'] in REQUIRED for a in s['items']]
    # Only the historical facts may use an old photograph.
    facts={a['id'] for s in edition['sections'] if s['name']=='Two Facts of the Day' for a in s['items']}
    optional=[a for s in edition['sections'] if s['name'] not in REQUIRED|{'English Vocabulary'} for a in s['items']]
    plans={};assigned=set()
    subjects=json.loads((ROOT/'photo-subjects.json').read_text());pool_pages=None
    cached_path=ROOT/'photo-cache.json'
    cached=json.loads(cached_path.read_text()) if cached_path.exists() else {}
    def pool_photo(article,query):
        nonlocal pool_pages
        text=' '.join(str(article.get(k,'')) for k in ('headline','summary','context','category')).lower()
        applicable=[row for row in subjects if re.search(row['pattern'],text)]
        applicable=[row for row in applicable if row['query']!='server racks' or re.search(r'server|comput|data cent',query,re.I)]
        specific=[row for row in applicable if row['query']!='server racks']
        applicable=specific or applicable
        if not applicable:return None
        for row in applicable:
            for photo in cached.get(row['query'],[]):
                if not valid_photo(photo) or photo_id(photo) in avoid:continue
                try:fetch(photo['url'],headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10)
                except Exception:continue
                return copy.deepcopy(photo)
        if cached_only:return None
        if pool_pages is None:
            titles=list(dict.fromkeys(title for row in subjects for title in row['files']))[:40]
            params=dict(action='query',format='json',titles='|'.join(titles),prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=1000)
            try:pool_pages=fetch('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),headers={'User-Agent':USER_AGENT},timeout=15).get('query',{}).get('pages',{})
            except Exception:pool_pages={}
        pages={page.get('title','').replace('_',' ').casefold():page for page in pool_pages.values()}
        for row in applicable:
            for title in row['files']:
                page=pages.get(title.replace('_',' ').casefold())
                if not page:continue
                try:photo=licensed_photo(page,row['query'],fetch,avoid)
                except Exception:continue
                if photo:
                    photo['caption']=photo['alt']=row['caption'];return photo
        return None
    for article in required+optional:
        existing=article.pop('image',None)
        known=existing if preserve_existing and valid_photo(existing) else next((manifest[sources[r]['url']] for r in article['source_ids'] if sources[r]['url'] in manifest),None)
        if known and valid_photo(known) and photo_id(known) not in assigned and (preserve_existing and known==existing or photo_id(known) not in avoid):
            try:fetch(known['url'],headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10)
            except Exception:known=None
            if known:article['image']=copy.deepcopy(known);avoid.add(photo_id(known));assigned.add(photo_id(known));continue
        plans[article['id']]=queries(article,sources)
    # Complete the mandatory sections before spending time on optional images.
    # Try all exact subjects once, then their concrete context alternatives.
    for group in (required,optional):
        for round_ in range(5):
            for article in group:
                if article.get('image') or time.monotonic()-fetch.started>fetch.seconds:continue
                choices=plans.get(article['id'],[])
                if round_>=len(choices):continue
                query=choices[round_];key=query.casefold();photo=None
                fetch.modern=article['id'] not in facts;fetch.neutral=key in PLACE_QUERIES
                for candidate in cached.get(key,[]):
                    if not valid_photo(candidate) or photo_id(candidate) in avoid:continue
                    try:fetch(candidate['url'],headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10)
                    except Exception:continue
                    photo=copy.deepcopy(candidate);break
                subject=(article['headline']+' '+query).lower()
                reference=next((urllib.parse.unquote(urllib.parse.urlsplit(sources[r]['url']).path[len('/wiki/'):]) for r in article['source_ids'] if urllib.parse.urlsplit(sources[r]['url']).hostname=='en.wikipedia.org' and urllib.parse.urlsplit(sources[r]['url']).path.startswith('/wiki/')),None)
                if not photo and (round_>0 or not article.get('photo_query')):photo=pool_photo(article,query)
                if not photo and not cached_only:photo=direct_subject_photo(query,subject,fetch,direct,reference,avoid)
                if not photo and not cached_only:
                    params=dict(action='query',format='json',generator='search',gsrsearch='file: '+query,gsrnamespace=6,gsrlimit=6,prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=1000)
                    try:
                        if key not in cache:cache[key]=fetch('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),headers={'User-Agent':USER_AGENT},timeout=12)
                        for page in cache[key].get('query',{}).get('pages',{}).values():
                            photo=licensed_photo(page,query,fetch,avoid)
                            if photo:break
                    except Exception:pass
                if not photo and not cached_only:
                    try:photo=openverse_photo(query,fetch,avoid)
                    except Exception:pass
                if not photo:
                    for row in library:
                        if any(word in key for word in row['keywords']) and valid_photo(row['photo']) and photo_id(row['photo']) not in avoid:
                            try:fetch(row['photo']['url'],headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10);photo=row['photo'];break
                            except Exception:pass
                if photo and valid_photo(photo) and photo_id(photo) not in avoid:
                    article['image']=copy.deepcopy(photo);avoid.add(photo_id(photo));assigned.add(photo_id(photo))
                    print('Licensed photo selected: '+article['id']+' — '+query,flush=True)
    return edition
