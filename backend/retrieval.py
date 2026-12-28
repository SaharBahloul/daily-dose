"""Bounded, permission-configured RSS retrieval and licensed context photography."""
import concurrent.futures, email.utils, hashlib, html, json, re, sys, time, urllib.parse
import xml.etree.ElementTree as ET
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

class TextOnly(HTMLParser):
    def __init__(self): super().__init__(convert_charrefs=True); self.parts=[]; self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','nav','header','footer','svg'): self.skip+=1
        if tag in ('p','h1','h2','li','br') and not self.skip:self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style','nav','header','footer','svg') and self.skip:self.skip-=1
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)
def text_only(value):
    parser=TextOnly();parser.feed(value);return re.sub(r'\s+',' ',''.join(parser.parts)).strip()
def safe_url(value,hosts=None):
    from backend.network import public_url
    if not public_url(value):return False
    p=urllib.parse.urlsplit(value)
    return p.scheme=='https' and bool(p.hostname) and not p.username and not p.password and (hosts is None or any(p.hostname==h or p.hostname.endswith('.'+h) for h in hosts))
def collect_sources(config,now,request):
    def one(source):
        if not source.get('approved') or not source.get('permission_note'):return []
        if not safe_url(source['url']):raise ValueError('Unsafe feed URL')
        if source.get('adapter')=='substack_public_rss' and urllib.parse.urlsplit(source['url']).query:raise ValueError('Use a public newsletter feed without subscriber tokens')
        try:
            raw=request(source['url'],headers={'User-Agent':'DailyDose/1.0 (+https://github.com/SaharBahloul/daily-dose)'},timeout=25)
            feed=ET.fromstring(raw);out=[];fetched=0
            entries=feed.findall('.//item')+feed.findall('.//{http://www.w3.org/2005/Atom}entry')
            for item in entries[:source.get('max_items',8)]:
                def val(rss,atom):return item.findtext(rss) or item.findtext('{http://www.w3.org/2005/Atom}'+atom) or ''
                url=val('link','id');link=item.find('{http://www.w3.org/2005/Atom}link')
                if link is not None:url=link.get('href','')
                if not safe_url(url):continue
                stamp=val('pubDate','published') or val('date','updated')
                try:
                    try:date=email.utils.parsedate_to_datetime(re.sub(r' EET$',' +0200',re.sub(r' EEST$',' +0300',stamp)))
                    except (ValueError,TypeError):date=__import__('datetime').datetime.fromisoformat(stamp.replace('Z','+00:00'))
                    if date.tzinfo is None or not now-timedelta(days=7)<=date<=now:continue
                except (ValueError,TypeError):continue
                title=text_only(val('title','title'));author=item.findtext('{http://purl.org/dc/elements/1.1/}creator') or val('author','author')
                if source.get('require_author') and not author:continue
                content=(val('description','summary') if source.get('excerpt_only') else item.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or val('description','summary') or val('content','content'))
                from backend.public_platforms import PAID_MARKERS,referenced_posts,public_reference_links
                newsletter=source.get('adapter')=='substack_public_rss'
                if newsletter:
                    feed_host=urllib.parse.urlsplit(source['url']).hostname.removeprefix('www.')
                    if urllib.parse.urlsplit(url).hostname.removeprefix('www.')!=feed_host or PAID_MARKERS.search(content) or any(k.lower() in ('token','access_token','auth','jwt','subscriber_id','email') for k,v in urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query)):continue
                public_refs=referenced_posts(content)
                references=public_reference_links(content,config.get('discovery',{}).get('reference_hosts',[])) if newsletter else []
                text=text_only(content)
                if source.get('excerpt_only') or newsletter:text=text[:1800]
                # Fetch only a configured publisher's own public article, never arbitrary model-selected URLs.
                if not newsletter and source.get('fetch_article') and fetched<source.get('fetch_article_max',4) and len(text)<900 and urllib.parse.urlsplit(url).hostname==urllib.parse.urlsplit(source['url']).hostname:
                    fetched+=1
                    try:
                        page=request(url,headers={'User-Agent':'DailyDose/1.0'},timeout=12)
                        article_html=page.decode('utf-8',errors='replace')
                        text=text_only(article_html)[:12000]
                        public_refs=(public_refs+referenced_posts(article_html))[:6]
                    except Exception:pass
                if len(text)<160:continue
                out.append(dict(linked_evidence_urls=references,source_type='newsletter_analysis' if newsletter else 'publisher',source_scope='public_rss_excerpt' if newsletter else 'retrieved_publisher_evidence',requires_corroboration=newsletter,publisher_group=source.get('publisher_group',''),platform_references=public_refs,id=hashlib.sha256(url.encode()).hexdigest()[:20],publisher=source['publisher'],url=url,published_at=date.isoformat(),retrieved_at=now.isoformat(),title=title,text=text[:6500],primary=source.get('primary',False),kind=source.get('kind','world'),author=text_only(author),license=source.get('license',''),license_url=source.get('license_url',''),score=sum(config.get('weights',{}).get(k,w)*source.get(k,.8) for k,w in [('reliability',.25),('importance',.30),('education',.20)])+config.get('weights',{}).get('freshness',.15)*max(0,1-(now-date).total_seconds()/604800)+config.get('weights',{}).get('originality',.10)))
            return out
        except Exception as exc:
            print('Feed unavailable: '+source['publisher']+' ('+type(exc).__name__+')',file=sys.stderr);return []
    found=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for rows in pool.map(one,config['sources']):found.extend(rows)
    # Established history/culture/science facts, explicitly labelled as reference material.
    # Retrieval date is not represented as the historical event/publication date.
    if config.get('include_on_this_day',False):
        try:
            calendar=now.astimezone(ZoneInfo('Europe/Paris')).strftime('%m/%d')
            data=request('https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/'+calendar,headers={'User-Agent':'DailyDose/1.0 (+https://github.com/SaharBahloul/daily-dose)'},timeout=20)
            if isinstance(data,bytes):data=json.loads(data)
            for entry in data.get('selected',[])[:12]:
                pages=entry.get('pages',[])
                if not pages:continue
                page=pages[0];url=page.get('content_urls',{}).get('desktop',{}).get('page','')
                if not safe_url(url,('wikipedia.org',)):continue
                historical_day=now.astimezone(ZoneInfo('Europe/Paris')).strftime('%B')+' '+str(now.astimezone(ZoneInfo('Europe/Paris')).day)+', '+str(entry['year'])
                fact=historical_day+': '+entry['text']
                found.append(dict(id=hashlib.sha256((calendar+fact).encode()).hexdigest()[:20],publisher='Wikipedia — On this day',url=url,published_at=now.isoformat(),retrieved_at=now.isoformat(),date_kind='reference_checked',historical_year=entry['year'],title=page.get('normalizedtitle',page.get('title','Historical reference')),text=fact+' '+page.get('extract','')[:2400],primary=False,kind='fact',author='Wikipedia contributors',license='CC BY-SA 4.0',license_url='https://creativecommons.org/licenses/by-sa/4.0/',score=.7))
        except Exception as exc:print('Historical fact reference unavailable: '+type(exc).__name__,file=sys.stderr)
    seen=set();unique=[]
    # Round-robin publishers so a large feed cannot dominate the model input.
    groups={}
    for row in sorted(found,key=lambda r:r['score'],reverse=True):
        key=re.sub(r'\W+','',row['title'].casefold())
        if row['url'] in seen or key in seen:continue
        seen.update((row['url'],key));groups.setdefault(row['publisher'],[]).append(row)
    while any(groups.values()):
        for rows in groups.values():
            if rows:unique.append(rows.pop(0))
    return unique

# Wikimedia asks automated clients to identify the project and a contact page.
USER_AGENT='DailyDose/1.0 (https://daily-dose-heh.pages.dev; https://github.com/SaharBahloul/daily-dose)'

def licensed_photo(page,query,request,avoid=None):
    info=page.get('imageinfo',[{}])[0];m=info.get('extmetadata',{})
    lic=m.get('LicenseShortName',{}).get('value','');url=info.get('thumburl',info.get('url',''));credit=text_only(m.get('Artist',{}).get('value',''))
    if info.get('mime') not in ('image/jpeg','image/png','image/webp'):return None
    media=(page.get('title','')+' '+m.get('Categories',{}).get('value','')+' '+m.get('ImageDescription',{}).get('value','')).lower().replace('_',' ').replace('-',' ')
    normalized_query=query.casefold().replace('_',' ').replace('-',' ')
    # Search rank is not a relevance check: a TED interview was returned for
    # an autonomous truck. Require a subject token in the actual filename,
    # plus substantial support in the retrieved image metadata. Omit uncertain
    # matches rather than attach a loosely related person's photograph.
    stop={'photograph','photography','photo','context','image','picture','view','close','official','with','from','that','this','their','company'}
    tokens={t for t in re.findall(r'[a-z]+',normalized_query) if len(t)>=4 and t not in stop}
    filename=page.get('title','').casefold().replace('_',' ').replace('-',' ')
    if not tokens or not any(t in filename for t in tokens) or sum(t in media for t in tokens)<max(1,(len(tokens)+1)//2):return None
    if 'sudan' in normalized_query and 'south sudan' not in normalized_query and 'south sudan' in media:return None
    if 'pioneer helmet' in normalized_query and 'pioneer' not in media:return None
    if 'portrait' in media or re.match(r'file:(?:hearing of|interview with|official photograph of)\s',filename):
        name=page.get('title','').removeprefix('File:').split(',',1)[0].replace('_',' ').casefold()
        tokens=[t for t in re.findall(r'[a-z]+',name) if len(t)>2 and t not in ('portrait','jpg','jpeg','png','official')]
        if len(tokens)<2 or not all(t in normalized_query for t in tokens[:2]):return None
    # A building photograph can include flags, a mural or a company logo.
    # Those incidental words in its description do not make it an illustration.
    if any(word in filename for word in ('logo','diagram','map.svg','flag','cartoon','illustration','montage','chart','screenshot','rendering','drawing','painting','engraving','lithograph','oil on canvas','postcard','stereograph','advertisement')):return None
    # A city photograph only shows the place. One taken at another disaster,
    # battle or protest would wrongly suggest it documents today's story.
    if getattr(request,'neutral',False) and re.search(r'\b(?:earthquake|hurricane|cyclone|flood(?:s|ed|ing)?|ruins?|rubble|destroyed|damaged?|destruction|explosion|bomb(?:ed|ing)?|attack|war|battle|soldiers?|army|navy|military|protests?|protesters|demonstration|demonstrators|riots?|euromaidan|refugees?|funeral)\b',media):return None
    # Never illustrate a story with graphic or identifying images of victims.
    if re.search(r'\b(?:corpses?|dead bod(?:y|ies)|bodies|casualt(?:y|ies)|wounded|injured|massacre|execution|autopsy|mass grave|surgery|naked|nude)\b',media):return None
    categories=m.get('Categories',{}).get('value','').lower()
    if any(label in categories for label in ('diagrams of','logos of','maps of','paintings by','drawings of')):return None
    if any(label in media for label in ('ai-generated','ai generated','computer-generated','midjourney','stable diffusion')):return None
    if any(label in media for label in ('illustration','lithograph','cartoon','engraving','artist impression',"artist's impression",'magazine cover','cover art')):return None
    if getattr(request,'modern',False) and (re.search(r'(?<!\d)(?:1[5-8][0-9]{2}|19[0-8][0-9])(?!\d)',filename) or re.search(r'\b(?:[1-9]|1[0-9])(?:st|nd|rd|th) century\b',media)):return None
    if getattr(request,'modern',False):
        # A daguerreotype of the Capitol must not illustrate today's news.
        years=[int(y) for y in re.findall(r'(?<!\d)(1[5-9][0-9]{2}|20[0-9]{2})(?!\d)',text_only(m.get('DateTimeOriginal',{}).get('value','')))]
        if years and max(years)<1990:return None
        if re.search(r'\b(?:daguerreotype|glass negative|stereocard|albumen|sepia|circa 1[89]\d\d|historical photo(?:graph)?)\b',media):return None
    width=info.get('thumbwidth') or info.get('width')
    if isinstance(width,int) and width<640:return None
    license_url=m.get('LicenseUrl',{}).get('value','').replace('http:','https:')
    if not (lic.startswith('CC BY') or lic in ('CC0','Public domain')) or not credit or len(credit)>1000 or not safe_url(url,('wikimedia.org',)):return None
    if not safe_url(info.get('descriptionurl',''),('commons.wikimedia.org',)) or (license_url and not safe_url(license_url)):return None
    photo=dict(url=url,alt=query+' — context photograph',caption='Context photograph: '+text_only(m.get('ImageDescription',{}).get('value',query))[:220]+'. This image does not document the reported development.',credit=credit,source_url=info['descriptionurl'],license=lic,license_url=license_url)
    from backend.freshness import photo_id
    if photo_id(photo) in (avoid or set()):return None
    request(url,headers={'User-Agent':USER_AGENT},method='HEAD',timeout=10)
    return photo

def direct_subject_photo(query,subject,request,cache,reference_title=None,avoid=None):
    # Exact subject-page lookup does not use Commons' overloaded search index.
    topics=[('myoelectric','i-LIMB'),('i-limb','i-LIMB'),('bionic','i-LIMB'),('restaurant','Restaurant'),('telemedicine','Telehealth'),('computer server','Server_room'),('united nations headquarters','Headquarters_of_the_United_Nations'),('congreso','Congress_of_Deputies'),('berlaymont','Berlaymont_building'),('pioneer helmet','Pioneer_Helmet'),('maradona','Diego_Maradona'),('rubio','Marco_Rubio'),('hellobetter','Psychotherapy'),('mental health','Psychotherapy'),('diabetes','Glucose_meter'),('oviva','Glucose_meter'),('benghazi','Benghazi'),('vingroup','Vinhomes_Central_Park'),('vincity','Vinhomes_Central_Park'),('federal reserve','Marriner_S._Eccles_Federal_Reserve_Board_Building'),('high street','High_street'),('boarded-up shops','High_street'),('bird flu','Domestic_turkey'),('solar farm','Photovoltaic_power_station'),('wind farm','Wind_farm')]
    topic=next((title for word,title in topics if word in subject),None)
    candidates=list(dict.fromkeys(([reference_title] if reference_title else [])+([topic] if topic else [])+[query.replace(' ','_')]))
    for title in candidates[:2]:
        if title not in cache:
            cache[title]=None
            try:
                summary=request('https://en.wikipedia.org/api/rest_v1/page/summary/'+urllib.parse.quote(title,safe=''),headers={'User-Agent':USER_AGENT},timeout=10)
                url=summary.get('originalimage',{}).get('source','');files=[]
                if safe_url(url,('wikimedia.org',)):files.append('File:'+urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit('/',1)[1]))
                # Page images provide multiple real views of the same subject,
                # without depending on the overloaded Commons search index.
                try:
                    extra=request('https://en.wikipedia.org/w/api.php?'+urllib.parse.urlencode(dict(action='query',format='json',titles=title,prop='images',imlimit=12)),headers={'User-Agent':USER_AGENT},timeout=10)
                    for page in extra.get('query',{}).get('pages',{}).values():files.extend(i['title'] for i in page.get('images',[]))
                except Exception:pass
                files=list(dict.fromkeys(files))[:13]
                if not files:continue
                params=dict(action='query',format='json',titles='|'.join(files),prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=1000)
                data=request('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),headers={'User-Agent':USER_AGENT},timeout=10)
                candidates=[]
                pages=list(data.get('query',{}).get('pages',{}).values())
                rank={name.replace('_',' ').casefold():i for i,name in enumerate(files)}
                pages.sort(key=lambda page:rank.get(page.get('title','').replace('_',' ').casefold(),999))
                for page in pages:
                    if reference_title and page.get('title','').replace('_',' ').casefold()!=files[0].replace('_',' ').casefold():
                        tokens=[t for t in re.findall(r'[a-z]+',reference_title.casefold()) if len(t)>3]
                        if tokens and not all(t in page.get('title','').replace('_',' ').casefold() for t in tokens):continue
                    try:
                        photo=licensed_photo(page,summary.get('title',query),request,avoid)
                        if not photo and not reference_title:photo=licensed_photo(page,query,request,avoid)
                        if photo:candidates.append(photo)
                        if len(candidates)>=3:break
                    except Exception:continue
                cache[title]=candidates
            except Exception as exc:
                if getattr(exc,'code',None)!=404:print('Subject photo unavailable: '+title[:80]+' ('+str(getattr(exc,'code',type(exc).__name__))+')',file=sys.stderr)
        from backend.freshness import photo_id
        if cache[title]:
            for photo in cache[title]:
                if photo_id(photo) not in (avoid or set()):return photo
    return None

def openverse_photo(query,request,avoid,subject=None,_page=1):
    """Independent free image index; licenses are rechecked on Commons itself."""
    params=dict(q=query,source='wikimedia',page_size=20,page=_page,mature='false',license='by,by-sa,cc0,pdm')
    data=request('https://api.openverse.org/v1/images/?'+urllib.parse.urlencode(params),headers={'User-Agent':USER_AGENT},timeout=12)
    titles=[];pageids=[]
    for image in data.get('results',[]):
        landing=image.get('foreign_landing_url','')
        if safe_url(landing,('commons.wikimedia.org',)) and '/wiki/File:' in landing:titles.append(urllib.parse.unquote(urllib.parse.urlsplit(landing).path.split('/wiki/',1)[1]))
        elif safe_url(landing,('commons.wikimedia.org',)):
            parsed=urllib.parse.urlsplit(landing)
            value=urllib.parse.parse_qs(parsed.query).get('curid',[''])[0] if parsed.path=='/w/index.php' else parsed.path.removeprefix('/wiki/Special:Redirect/page/') if parsed.path.startswith('/wiki/Special:Redirect/page/') else ''
            if re.fullmatch(r'[1-9][0-9]{0,11}',value):pageids.append(value)
    # Openverse commonly returns stable Commons curid links rather than File:
    # URLs. Resolve their numeric IDs through the same bounded metadata API;
    # license, filename relevance and destination checks still run below.
    selectors=([{'titles':'|'.join(titles[:20])}] if titles else [])+([{'pageids':'|'.join(pageids[:20])}] if pageids else [])
    for selector in selectors:
        params=dict(action='query',format='json',**selector,prop='imageinfo',iiprop='url|extmetadata|mime',iiurlwidth=1000)
        files=request('https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(params),headers={'User-Agent':USER_AGENT},timeout=10)
        for page in files.get('query',{}).get('pages',{}).values():
            try:
                photo=licensed_photo(page,query,request,avoid)
                if photo:return photo
            except Exception:continue
    if _page==1 and data.get('page_count',1)>1:
        return openverse_photo(query,request,avoid,subject,_page=2)
    return None

def attach_photos(edition,evidence,request,limit=32,used_images=None,preserve_existing=False,cached_only=False):
    from backend.photos import attach
    return attach(edition,evidence,request,limit,used_images,preserve_existing,cached_only)
