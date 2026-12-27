"""Per-section freshness and cross-edition repetition checks."""
import hashlib,json,re,unicodedata,urllib.parse

def canonical_url(value):
    p=urllib.parse.urlsplit(value)
    query=urllib.parse.urlencode(sorted((k,v) for k,v in urllib.parse.parse_qsl(p.query) if not k.lower().startswith('utm_') and k.lower() not in ('fbclid','gclid','mc_eid','mc_cid')))
    return urllib.parse.urlunsplit((p.scheme,p.netloc.lower(),p.path.rstrip('/'),query, ''))

def photo_id(photo):
    def commons_key(name):
        value=unicodedata.normalize('NFC',urllib.parse.unquote(name)).replace(' ','_').casefold()
        # These two files are cropped/full views of the same credited Flickr
        # photograph, so they share the same repetition identity.
        if value=='i-limb.jpg':value='i-limb_(2608250622).jpg'
        return 'commons:'+value
    url=photo.get('source_url','')
    if 'commons.wikimedia.org/wiki/File:' in url:
        return commons_key(urllib.parse.urlsplit(url).path.split('/wiki/File:',1)[1])
    url=photo.get('url','');p=urllib.parse.urlsplit(url);parts=p.path.split('/')
    if p.hostname and p.hostname.endswith('wikimedia.org'):
        try:name=parts[parts.index('thumb')+3] if 'thumb' in parts else parts[-1]
        except IndexError:name=parts[-1]
        return commons_key(name)
    return canonical_url(url)

def headline_key(value):return re.sub(r'\W+','',value.casefold())

def term_keys(value):return {headline_key(part) for part in re.split(r'[/;|]',value) if headline_key(part)}

def extend_history(previous,path):
    from pathlib import Path
    if Path(path).exists():
        cached=json.loads(Path(path).read_text())
        previous['all_term_keys']=cached.get('all_term_keys',[])
        previous['all_fact_urls']=cached.get('all_fact_urls',[])
        previous['used_images']=list(set(previous['used_images'])|set(cached.get('recent_images',{})))
        previous['startup_urls']=list(set(previous['startup_urls'])|{r['url'] for r in cached.get('recent_startups',[])})
    return previous

def section_fingerprint(section,sources):
    lookup={s['id']:s for s in sources}
    items=[{**{k:a.get(k,'') for k in ['headline','summary','context','why_it_matters','term','translation','example','usage_context']},'sources':sorted(canonical_url(lookup[r]['url']) for r in a.get('source_ids',[]) if r in lookup)} for a in section['items']]
    return hashlib.sha256(json.dumps(items,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def history(rows):
    result={'headlines':[],'fact_headlines':[],'fact_urls':[],'startup_urls':[],'terms':[],'used_images':[],'nonnews_headlines':[],'section_fingerprints':{},'read_urls':[]}
    from pathlib import Path
    registry={}
    for path in [Path(__file__).parent/'article-photos.json',Path(__file__).parent.parent/'frontend/src/article-photos.json']:
        if path.exists():registry.update(json.loads(path.read_text()))
    for i,row in enumerate(rows):
        payload=row['payload'];lookup={s['id']:s for s in payload.get('sources',[])}
        for section in payload['sections']:
            name=section['name']
            if section['items']:result['section_fingerprints'].setdefault(name,[]).append(section_fingerprint(section,payload.get('sources',[])))
            for a in section['items']:
                if i<7:result['headlines'].append(a['headline'])
                if name!='World Today':result['nonnews_headlines'].append(headline_key(a['headline']))
                photo=a.get('image') or next((registry[lookup[r]['url']] for r in a.get('source_ids',[]) if r in lookup and lookup[r]['url'] in registry),None)
                if photo:result['used_images'].append(photo_id(photo))
                urls=[canonical_url(lookup[r]['url']) for r in a.get('source_ids',[]) if r in lookup]
                if name=='Two Facts of the Day':result['fact_headlines'].append(a['headline']);result['fact_urls'].extend(urls)
                if name in ('World Today','Emerging Trends','Career Intelligence') and i<7:result['read_urls'].extend(urls)
                if name=='Startup Radar' and i<7:result['startup_urls'].extend(urls)
                if name=='English Vocabulary':result['terms'].append(a.get('term',''))
    return result

def prompt_history(previous):
    if not isinstance(previous,dict):return {'headlines':previous}
    return {k:previous.get(k,[]) for k in ['headlines','fact_headlines','fact_urls','startup_urls','terms','all_term_keys']}
