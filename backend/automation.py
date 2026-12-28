"""Shared daily generation, a separate evidence audit, quality gates and atomic publication."""
import argparse, copy, json, os, re, sys, uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.retrieval import attach_photos,collect_sources,safe_url
from backend.freshness import history,prompt_history,section_fingerprint,canonical_url,headline_key,term_keys,extend_history
ROOT=Path(__file__).parent
PARIS=ZoneInfo('Europe/Paris')

DEVELOPMENT=re.compile(r"\b(raises?|raised|raising|secures?|secured|scores?|nabs?|lands|closes|funding|financing|seed|pre-seed|series [a-z]|venture debt|backs|backing|backed|acquires?|acquired|acquisition|buys?|merges?|launch(?:es|ed)?|unveils?|debuts?|introduces|partners?|partnership|expands?|expansion|opens|spinout|spins out|breakthrough|wins|shuts? down)\b",re.I)
NOT_DEVELOPMENT=re.compile(r"\b(hacks?|hacked|hackers?|fraud|scams?|theft|stolen|cyberattack|lawsuit|sued|ipos in|regulators?|inspects?|myths?|trends|predictions|pipeline|opinion|interview|things to|how to|year in review)\b",re.I)

def startup_development(*titles):
    """True when a headline reports a company's own funding, product, deal or expansion."""
    text=' '.join(t for t in titles if t)
    return bool(DEVELOPMENT.search(text)) and not NOT_DEVELOPMENT.search(text)

def prefer_developments(edition,evidence,floor):
    """Remove off-topic Startup Radar items, but never go below floor because of it.

    This is an editorial preference: any problem here returns the draft unchanged.
    """
    try:
        draft=copy.deepcopy(edition);titles={r['id']:r.get('title','') for r in evidence};notes=[]
        section=next(x for x in draft['sections'] if x['name']=='Startup Radar')
        on_topic=lambda a:startup_development(a['headline'],*[titles.get(r,'') for r in a['source_ids']])
        good=[a for a in section['items'] if on_topic(a)];weak=[a for a in section['items'] if not on_topic(a)]
        keep=weak[:max(0,floor-len(good))]
        notes=['Startup Radar / '+str(a.get('id','unknown'))+": not a company's own funding, product, deal or expansion; choose another startup" for a in weak if a not in keep]
        section['items']=good+keep
        if notes:print('Off-topic startup items removed: '+str(len(notes)),flush=True)
        return draft,notes
    except Exception as exc:
        print('Startup preference skipped: '+type(exc).__name__,flush=True);return edition,[]

DETAIL_SECTIONS=('World Today','Startup Radar','Emerging Trends','Career Intelligence')
DETAIL_TARGET=450

def thin_items(edition,evidence):
    """Items shorter than their own evidence could support. Short sources are not penalised."""
    size={r['id']:len(r.get('text','')) for r in evidence};thin=[]
    for section in edition['sections']:
        if section['name'] not in DETAIL_SECTIONS:continue
        for a in section['items']:
            available=sum(size.get(r,0) for r in a['source_ids'])
            if len(a['summary'])<min(DETAIL_TARGET,available*0.5):thin.append(a['id'])
    return thin

def budget(evidence,previous,config):
    # Reserve room for instructions and the correction/audit prompt, not just feed text.
    remaining=config['max_input_chars']-len((ROOT/'prompt.txt').read_text())-len(json.dumps(prompt_history(previous)))-72000
    selected=[]
    # Every section needs spare candidates: one rejected item must not leave the
    # edition below its minimum. Short fact references come first so a long
    # article cannot crowd them out of a finite model budget.
    references=[r for r in evidence if r.get('kind')=='fact'][:6]
    priority={r['id'] for r in references}
    startup_candidates=[r for r in evidence if r.get('allowed_startup_report')]
    startup_candidates.sort(key=lambda r:not startup_development(r.get('title','')))
    background=[r for r in evidence if r.get('kind') not in ('fact','world','startup','innovation')]
    reporting=[r for r in evidence if r.get('allowed_current_news')][:7]+startup_candidates[:6]+background[:2]
    reporting+=startup_candidates[6:12]+[r for r in evidence if r.get('allowed_current_news')][7:13]+background[2:5]
    reporting=[r for r in reporting if r['id'] not in priority]
    priority.update(r['id'] for r in reporting)
    ordered=references+reporting+[r for r in evidence if r['id'] not in priority]
    for original in ordered:
        row=copy.deepcopy(original)
        row['text']=row['text'][:1500 if row.get('kind')=='fact' else 3500]
        from backend.schema import prepare_evidence
        try:prepare_evidence([row])
        except ValueError:continue
        size=len(json.dumps(row))
        if size<=remaining:selected.append(row);remaining-=size
    if not selected:raise ValueError('No evidence within input budget')
    return selected

def normalize_sections(edition):
    from backend.pipeline import SECTIONS
    if not isinstance(edition,dict) or not isinstance(edition.get('sections'),list):raise ValueError('Invalid edition structure')
    aliases={'World news':'World Today','World News':'World Today','Startups':'Startup Radar','Vocabulary':'English Vocabulary'}
    mapped={}
    for section in edition['sections']:
        name=aliases.get(section.get('name'),section.get('name'))
        if name not in SECTIONS or name in mapped:raise ValueError('Unknown or duplicate editorial section')
        mapped[name]={**section,'name':name}
    # Earnings are optional in the five-section reader; no facts are invented here.
    mapped.setdefault('Real Earnings',{'name':'Real Earnings','items':[]})
    if set(mapped)!=set(SECTIONS):raise ValueError('Missing required editorial section')
    edition['sections']=[mapped[name] for name in SECTIONS]
    return edition

def retrospective_startup(source):
    return bool(re.search(r"year.in.review|year.end.review|a look back|\b20\d{2} story\b|the people we met|to watch in 20\d{2}",source.get('title',''),re.I))

def startup_event_current(article,day):
    try:
        event=datetime.fromisoformat(article.get('event_date') or '').date()
        return 0<=(datetime.fromisoformat(day).date()-event).days<7
    except (ValueError,TypeError):return False

def item_concern(section,item,lookup,day,previous):
    """Per-item publication rules, so one bad item is dropped instead of failing the edition."""
    if len(item['summary'])<35:return 'Summary shorter than 35 characters'
    refs=[lookup[r] for r in item['source_ids']]
    if any(not safe_url(r['url']) for r in refs):return 'Unsafe source URL'
    if section=='World Today':
        if item.get('region') not in ['Europe','Africa','Asia','Middle East','North America','Latin America','Global']:return 'Missing world region'
        if not any(r.get('kind')=='world' and 0<=(datetime.fromisoformat(day).date()-datetime.fromisoformat(r['published_at']).astimezone(PARIS).date()).days<2 for r in refs):return 'No fresh allowed_current_news=true evidence'
    if section=='Startup Radar':
        if not any(r.get('kind') in ('startup','innovation') and not retrospective_startup(r) for r in refs):return 'No recent startup development evidence'
        if not startup_event_current(item,day):return 'Startup event_date missing or outside the previous seven calendar dates'
    if section!='World Today' and headline_key(item['headline']) in previous.get('nonnews_headlines',[]):return 'Repeated non-news topic headline'
    return None

SECTION_LIMITS={'World Today':7,'Startup Radar':5,'English Vocabulary':8,'Two Facts of the Day':2}

def trim_surplus(edition):
    """Drop validated extras above the editorial maximum, keeping regional diversity."""
    edition=copy.deepcopy(edition)
    for section in edition['sections']:
        items=section['items'];limit=SECTION_LIMITS.get(section['name'],len(items))
        while len(items)>limit:
            index=len(items)-1
            if section['name']=='World Today':
                regions=[a.get('region') for a in items]
                index=next((i for i in range(len(items)-1,-1,-1) if regions[i]=='Global' or regions.count(regions[i])>1),index)
            items.pop(index)
    return edition

def quality(edition,evidence,day,config,previous=None,floors=None):
    """Truth, freshness and provenance rules never change; floors only sets quotas."""
    from backend.pipeline import validate
    from backend.publication_state import FULL,meets
    floors=floors or FULL
    from backend.schema import validate_storage_text
    validate_storage_text(edition)
    validate(edition,evidence,day,config.get('minimum_articles',15) if floors['articles'] is None else floors['articles'],minimum_facts=floors['minimums'][6])
    counts=[len(s['items']) for s in edition['sections']]
    if not meets(counts,floors) or counts[5]>8:raise ValueError('Incomplete required sections: '+json.dumps(dict(zip([s['name'] for s in edition['sections']],counts)))+'. Required: World Today 5–7, Startup Radar 4–5, Emerging Trends >=1, Career Intelligence >=1, English Vocabulary 5–8 NEW terms, Two Facts of the Day exactly 2')
    if counts[0]>7 or counts[1]>5:raise ValueError('Editorial quota exceeded')
    sources={s['id']:s for s in evidence};regions=set();world_publishers=set();seen={}
    for section in edition['sections']:
        for a in section['items']:
            if not isinstance(a.get('summary'),str) or len(a['summary'])<35:raise ValueError('Explanation too short in '+section['name']+' / '+str(a.get('id','unknown'))+': summary must contain at least 35 characters, including vocabulary definitions; expand only supported explanation or educational definition without inventing facts')
            headline=re.sub(r'\W+','',a['headline'].casefold())
            if headline in seen:raise ValueError('Duplicate headline '+repr(a['headline'])+' in '+a['id']+' and '+seen[headline]+'. Replace one with a distinct supported topic')
            seen[headline]=a['id']
            if any(not safe_url(sources[r]['url']) for r in a['source_ids']):raise ValueError('Unsafe source URL')
            from backend.public_platforms import corroboration_error
            concern=corroboration_error(a,sources)
            if concern:raise ValueError(concern)
            if section['name']=='World Today':
                if a.get('region') not in ['Europe','Africa','Asia','Middle East','North America','Latin America','Global']:raise ValueError('Missing world region')
                regions.add(a['region']);world_publishers.update(sources[r]['publisher'] for r in a['source_ids'])
                if not any(sources[r].get('kind')=='world' and 0<=(datetime.fromisoformat(day).date()-datetime.fromisoformat(sources[r]['published_at']).astimezone(PARIS).date()).days<2 for r in a['source_ids']):raise ValueError('News lacks fresh world evidence for '+a['id'])
            if section['name']=='Startup Radar':
                if not any(sources[r].get('kind') in ['startup','innovation'] and not retrospective_startup(sources[r]) for r in a['source_ids']):raise ValueError('Startup lacks recent development evidence; annual retrospectives are not fresh announcements')
                if not startup_event_current(a,day):raise ValueError('Startup development date outside previous seven calendar dates for '+a['id']+'; replace it with a genuinely recent supported funding/product/development, not a recently published retrospective')
            if section['name']=='English Vocabulary':
                for f in ['term','translation','example','usage_context']:
                    if not isinstance(a.get(f),str) or not a[f].strip():raise ValueError('Missing vocabulary '+f)
    needed=config.get('min_world_regions',3) if floors['regions'] is None else floors['regions']
    if len(regions-{'Global'})<needed:raise ValueError('Insufficient regional diversity: need '+str(needed)+' distinct named regions, currently '+', '.join(sorted(regions))+'. Global does not count as a named region')
    if previous:
        old_facts={t.casefold() for t in previous.get('fact_headlines',[])}
        if any(a['headline'].casefold() in old_facts for a in edition['sections'][6]['items']):raise ValueError('Repeated fact')
        old_terms={key for t in previous.get('terms',[]) for key in term_keys(t)}|set(previous.get('all_term_keys',[]))
        current=[a['term'].casefold() for a in edition['sections'][5]['items']]
        if len(set(current))!=len(current):raise ValueError('Duplicate vocabulary')
        if any(term_keys(t).intersection(old_terms) for t in current):raise ValueError('Repeated vocabulary requires intentional revision policy')
        for section in edition['sections']:
            for a in section['items']:
                urls={canonical_url(sources[r]['url']) for r in a['source_ids']}
                if section['name']=='Two Facts of the Day' and urls.intersection(set(previous.get('fact_urls',[]))|set(previous.get('all_fact_urls',[]))):raise ValueError('Previously used fact reference; choose a different fact')
                if section['name']=='Startup Radar' and not any(sources[r].get('kind') in ('startup','innovation') and canonical_url(sources[r]['url']) not in previous.get('startup_urls',[]) for r in a['source_ids']):raise ValueError('Repeated startup development; choose a different source/development')
                if section['name']!='World Today' and headline_key(a['headline']) in previous.get('nonnews_headlines',[]):raise ValueError('Repeated non-news topic headline')
            if section['items'] and section_fingerprint(section,evidence) in previous.get('section_fingerprints',{}).get(section['name'],[]):raise ValueError('Section content unchanged: '+section['name'])
    # Preserve rights/attribution, not the source's full text, in the public snapshot.
    edition['sources']=[{k:s.get(k,'') for k in ['id','publisher','url','published_at','author','license','license_url','title','date_kind','kind','source_type','source_scope','platform_references']} for s in evidence if s['id'] in {r for sec in edition['sections'] for a in sec['items'] for r in a['source_ids']}]
    for source in edition['sources']:
        if not isinstance(source.get('platform_references'),list):source['platform_references']=[]
    generated_at=datetime.now(PARIS).isoformat()
    for section in edition['sections']:
        section['updated_at']=generated_at;section['content_fingerprint']=section_fingerprint(section,evidence)
    edition['automation']={'status':'validated','policy_version':2,'generated_at':generated_at,'limitations':'AI-assisted explanations; automated checks and a separate evidence audit reduce errors but do not prove every claim.'}
    return edition

def merge_additions(live,extra):
    """Add newly audited items to short sections; live text is never altered or removed."""
    from backend.publication_state import FULL
    merged=normalize_sections(copy.deepcopy(live));additions=normalize_sections(copy.deepcopy(extra));added=[]
    known={s['id']:s for s in merged['sources']};fresh={s['id']:s for s in additions['sources']}
    items=[a for s in merged['sections'] for a in s['items']]
    ids={a['id'] for a in items};headlines={headline_key(a['headline']) for a in items};terms={k for a in items if a.get('term') for k in term_keys(a['term'])}
    for index,(section,new) in enumerate(zip(merged['sections'],additions['sections'])):
        name=section['name'];limit=SECTION_LIMITS.get(name,2)
        if name=='Real Earnings' or len(section['items'])>=FULL['minimums'][index]:continue
        used={canonical_url(known[r]['url']) for a in section['items'] for r in a['source_ids'] if r in known}
        for item in new['items']:
            if len(section['items'])>=limit:break
            urls={canonical_url(fresh[r]['url']) for r in item['source_ids']}
            if headline_key(item['headline']) in headlines or (name!='English Vocabulary' and urls&used) or (item.get('term') and term_keys(item['term'])&terms):continue
            base=item['id'][:70];number=2
            while item['id'] in ids:item['id']=base+'-'+str(number);number+=1
            section['updated_at']=new.get('updated_at',section.get('updated_at'))
            section['items'].append(item);added.append(item['id']);ids.add(item['id']);headlines.add(headline_key(item['headline']));used|=urls
            if item.get('term'):terms|=term_keys(item['term'])
            for r in item['source_ids']:
                if r not in known:known[r]=fresh[r];merged['sources'].append(fresh[r])
    return merged,added

def supported_draft(edition,evidence,day,previous=None):
    """Discard invalid articles, never alter their claims or relax edition gates."""
    from backend.pipeline import validate,SECTIONS
    from backend.schema import validate_storage_text
    draft=normalize_sections(copy.deepcopy(edition));notes=[];ids=set();headlines=set();previous=previous or {};lookup={s['id']:s for s in evidence}
    draft.pop('_validation_notes',None)
    for section in draft['sections']:
        kept=[]
        for item in section['items']:
            try:
                validate_storage_text(item)
                single={'edition_date':draft['edition_date'],'sections':[{'name':name,'items':[item] if name==section['name'] else []} for name in SECTIONS]}
                validate(single,evidence,day,minimum=0,_article_only=True)
                from backend.public_platforms import corroboration_error
                concern=corroboration_error(item,lookup)
                if concern:raise ValueError(concern)
                key=re.sub(r'\W+','',item['headline'].casefold())
                if item['id'] in ids or key in headlines:raise ValueError('Duplicate article ID or headline')
                if section['name']=='English Vocabulary' and any(not isinstance(item.get(f),str) or not item[f].strip() for f in ['term','translation','example','usage_context']):raise ValueError('Incomplete vocabulary')
                if section['name']=='English Vocabulary' and term_keys(item['term']).intersection({key for term in previous.get('terms',[]) for key in term_keys(term)}|set(previous.get('all_term_keys',[]))):raise ValueError('Previously taught vocabulary; choose a new term')
                if section['name']=='Startup Radar' and not any(lookup[r].get('kind') in ('startup','innovation') and canonical_url(lookup[r]['url']) not in previous.get('startup_urls',[]) for r in item['source_ids']):raise ValueError('Previously published startup development or missing startup report; choose an unused allowed_startup_report=true source')
                if section['name']=='Two Facts of the Day' and {canonical_url(lookup[r]['url']) for r in item['source_ids']}.intersection(set(previous.get('fact_urls',[]))|set(previous.get('all_fact_urls',[]))):raise ValueError('Previously published fact reference; choose a new fact')
                concern=item_concern(section['name'],item,lookup,day,previous)
                if concern:raise ValueError(concern)
                ids.add(item['id']);headlines.add(key);kept.append(item)
            except (ValueError,TypeError,KeyError) as exc:
                label=item.get('id','unknown') if isinstance(item,dict) else 'invalid item'
                notes.append(section['name']+' / '+label+': '+str(exc))
        section['items']=kept
    if notes:print('Discarded unsupported/incomplete items: '+str(len(notes)),flush=True)
    return draft,notes

def expand_thin(edition,reviewed,evidence,day,config,previous,audit,startup_floor,check):
    """Use one spare request to lengthen thin explanations.

    The already valid edition is the fallback for every error, so asking for
    more detail can never delay or prevent publication.
    """
    from backend import pipeline
    try:
        thin=thin_items(edition,evidence)
        if len(thin)<3 or not pipeline._model_call_count or pipeline._model_call_count>=config['max_calls']:return edition,{}
        print('One bounded request for more detail: '+str(len(thin))+' short explanations',flush=True)
        draft=copy.deepcopy(reviewed)
        draft['_validation_notes']=['DETAIL: This edition is already valid. Keep every item, id, headline, event_date and citation. Rewrite only the summary of these items as a fuller self-contained explanation of 80–140 words, using who, what, where, when, background and consequences that are explicitly in their cited evidence: '+', '.join(thin)+'. Add no number, name, date, motive or claim that the cited evidence does not contain. If the evidence is short, stay shorter rather than inventing. Return the complete seven-section edition JSON.']
        # Short timeout, no retry: a slow optional request must not use up the job time.
        longer,usage=audit(draft,evidence,day,{**config,'max_retries':0,'request_timeout_seconds':120},previous)
        longer,_=supported_draft(longer,evidence,day,previous)
        longer,_=prefer_developments(longer,evidence,startup_floor)
        longer=check(longer)
        same_or_more=all(len(b['items'])>=len(a['items']) for a,b in zip(edition['sections'],longer['sections']))
        if same_or_more and len(thin_items(longer,evidence))<len(thin):
            print('Fuller explanations passed every check.',flush=True);return longer,usage
        print('Fuller version not better; keeping the valid edition.',flush=True);return edition,usage
    except Exception as exc:
        print('More detail unavailable: '+type(exc).__name__+'; keeping the valid edition.',flush=True);return edition,{}

def run_pipeline(config,day,now,previous,request,generate,audit,research=None,on_validated=None,topup=False):
    collected=collect_sources(config,now,request)
    research_usage={}
    if research:
        discovered,research_usage=research(collected,now,previous,config,request)
        seen={s['url'] for s in collected}
        new=[]
        for row in discovered:
            if row['url'] not in seen:new.append(row);seen.add(row['url'])
        old=collected;collected=[]
        for i in range(max(len(old),len(new)*2)):
            if i<len(old):collected.append(old[i])
            if i%2==0 and i//2<len(new):collected.append(new[i//2])
    used_facts=set(previous.get('fact_urls',[]))|set(previous.get('all_fact_urls',[]))
    collected=[r for r in collected if r.get('kind')!='fact' or canonical_url(r['url']) not in used_facts]
    # Do not offer pages already used for news, trends or careers this week.
    already_read=set(previous.get('read_urls',[]))
    collected=[r for r in collected if r.get('kind')=='fact' or canonical_url(r['url']) not in already_read]
    for row in collected:
        age=(datetime.fromisoformat(day).date()-datetime.fromisoformat(row['published_at']).astimezone(PARIS).date()).days
        row['allowed_current_news']=row.get('kind')=='world' and 0<=age<2
        row['allowed_startup_report']=row.get('kind') in ('startup','innovation') and 0<=age<7 and canonical_url(row['url']) not in previous.get('startup_urls',[]) and not retrospective_startup(row)
    # Already-covered startup reports are not candidates for this daily
    # selection. Keeping them in the finite evidence budget tempted the model
    # to reuse them and crowded out genuinely unused developments.
    collected=[r for r in collected if (r.get('kind') not in ('startup','innovation') or r['allowed_startup_report']) and (r.get('kind')!='world' or r['allowed_current_news'])]
    # With enough genuine company news, other startup-publication articles stay
    # available as background but are not offered for Startup Radar.
    developments=[r for r in collected if r['allowed_startup_report'] and startup_development(r.get('title',''))]
    if len(developments)>=8:
        for row in collected:row['allowed_startup_report']=row['allowed_startup_report'] and startup_development(row.get('title',''))
    evidence=budget(collected,previous,config)
    kinds={}
    for row in evidence:kinds[row['kind']]=kinds.get(row['kind'],0)+1
    print('Retrieved evidence:',json.dumps(kinds),'publishers:',len({e['publisher'] for e in evidence}))
    from backend.publication_state import PARTIAL,TOPUP
    if not topup and (kinds.get('world',0)<PARTIAL['minimums'][0] or kinds.get('startup',0)+kinds.get('innovation',0)<PARTIAL['minimums'][1]):raise ValueError('Insufficient fresh world/startup evidence')
    raw,usage1=generate(evidence,day,config,previous)
    raw,discarded=supported_draft(raw,evidence,day,previous)
    if discarded:raw['_validation_notes']=discarded
    # Always perform a separate evidence-audit pass; it can correct unsupported prose, but not invent evidence.
    reviewed,usage2=audit(raw,evidence,day,config,previous)
    reviewed,discarded=supported_draft(reviewed,evidence,day,previous)
    startup_floor=0 if topup else PARTIAL['minimums'][1]
    reviewed,off_topic=prefer_developments(reviewed,evidence,startup_floor);discarded+=off_topic
    repair_usage={}
    def check(candidate,floors=None):
        return quality(trim_surplus(normalize_sections(candidate)),evidence,day,config,previous,floors)
    try:
        edition=check(reviewed,TOPUP if topup else None)
        if not topup:edition,repair_usage=expand_thin(edition,reviewed,evidence,day,config,previous,audit,startup_floor,check)
    except ValueError as first_error:
        from backend import pipeline
        if topup:raise
        candidates=[reviewed]
        if pipeline._model_call_count and pipeline._model_call_count<config['max_calls']:
            print('One bounded correction for: '+str(first_error),flush=True)
            repair='CORRECTION: Fix this deterministic validation failure without adding unsupported facts: '+str(first_error)+'. Discarded invalid items: '+json.dumps(discarded)+'. Do not restore unsupported claims from discarded items. Fill missing slots with distinct genuinely supported topics. Every World Today item MUST cite a source with allowed_current_news=true. World Today MUST cover at least FOUR distinct named regions, excluding Global. Assign the region where the principal reported event occurs, not its potential worldwide impact. Every Startup Radar item MUST cite allowed_startup_report=true. Keep the required minimum coverage; replace stale stories using the fresh evidence. Return the complete seven-section edition JSON.'
            draft=copy.deepcopy(reviewed);draft['_validation_notes']=[repair]
            try:
                corrected,repair_usage=audit(draft,evidence,day,config,previous)
                corrected,discarded=supported_draft(corrected,evidence,day,previous)
                corrected,off_topic=prefer_developments(corrected,evidence,startup_floor);discarded+=off_topic
                candidates.insert(0,corrected);reviewed=corrected
            except Exception as exc:
                # The first draft already passed its own complete audit.
                print('Correction unavailable: '+type(exc).__name__+'; keeping the audited draft.',flush=True)
        edition=None;final_error=first_error
        for floors in (None,PARTIAL):
            for candidate in candidates:
                try:edition=check(candidate,floors);break
                except ValueError as exc:
                    if floors is None:final_error=exc
            if edition:break
        if not edition:
            Path('artifacts').mkdir(exist_ok=True)
            Path('artifacts/validation-diagnostic.json').write_text(json.dumps({'error':str(final_error),'initial_error':str(first_error),'counts':{s.get('name','unknown'):len(s.get('items',[])) for s in (reviewed.get('sections',[]) if isinstance(reviewed,dict) else [])},'source_count':len(evidence),'discarded_items':discarded[:50],'eligible_startup_sources':sum(bool(s.get('allowed_startup_report')) for s in evidence)},indent=2))
            raise final_error
        if floors is PARTIAL:print('PARTIAL EDITION: publishing every verified item now; later runs add what is missing. Reason: '+str(final_error),flush=True)
    except TypeError as exc:
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/validation-diagnostic.json').write_text(json.dumps({'error':str(exc),'counts':{s.get('name','unknown'):len(s.get('items',[])) for s in (reviewed.get('sections',[]) if isinstance(reviewed,dict) else [])},'source_count':len(evidence),'discarded_items':discarded[:50],'eligible_startup_sources':sum(bool(s.get('allowed_startup_report')) for s in evidence)},indent=2))
        raise
    edition['automation']['evidence_audit']={'status':'completed','scope':'content, figures, dates, source identity and provenance','source_policy':'public-platforms-v1','same_provider':True}
    if on_validated:
        pending=copy.deepcopy(edition)
        for section in pending['sections']:
            for article in section['items']:
                article.pop('image',None);article.pop('evidence_quotes',None)
        pending['automation']['photos']={'status':'pending'}
        on_validated(pending)
    print('Content and source audit passed; '+('publishing text without waiting for photos' if config.get('publish_text_first') else 'attaching licensed photographs'),flush=True)
    if not config.get('publish_text_first',False):
        attach_photos(edition,evidence,request,config.get('max_photo_lookups',24),used_images=previous.get('used_images',[]))
    else:
        for section in edition['sections']:
            for article in section['items']:article.pop('image',None)
        print('Text-first publication: photos are optional and cannot delay the edition.',flush=True)
    photo_sections=sum(any(a.get('image') for a in s['items']) for s in edition['sections'] if s['name']!='English Vocabulary')
    photos=sum(bool(a.get('image')) for s in edition['sections'] for a in s['items'])
    subjects=sum(len(s['items']) for s in edition['sections'] if s['name']!='English Vocabulary')
    edition['automation']['photos']={'attached':photos,'subjects':subjects,'status':'complete' if photos==subjects else 'partial'}
    if config.get('require_photo_minimum',False) and (photos<3 or photo_sections<2):raise ValueError('Insufficient licensed subject photographs: '+str(photos)+' placements across '+str(photo_sections)+' sections')
    if config.get('require_all_story_photos',False):
        from backend.photos import validate_required
        edition['automation']['photos']['required_coverage']=validate_required(edition,previous)
    if photos<subjects:print('Publishing validated text with '+str(photos)+'/'+str(subjects)+' distinct licensed subject photos; no unrelated/repeated filler',flush=True)
    from backend import pipeline
    for section in edition['sections']:
        for article in section['items']:
            article.pop('evidence_quotes',None)
            # The separate photo job needs these subjects. They stay private:
            # export_public only copies whitelisted reader fields.
            if not config.get('publish_text_first',False):
                article.pop('photo_query',None);article.pop('photo_context_query',None)
    usage={'calls':pipeline._model_call_count or 2,'research':research_usage,'generation':usage1,'evidence_audit':usage2,'bounded_correction':repair_usage,'photos':photos,'source_counts':kinds}
    from backend.schema import validate_storage_text
    validate_storage_text(edition)
    return edition,evidence,usage

def completed_audit(edition):
    audit=edition.get('automation',{}).get('evidence_audit',{})
    return isinstance(audit,dict) and audit.get('status')=='completed' and audit.get('source_policy')=='public-platforms-v1'

DRAFT_MAX_AGE_SECONDS=21600

def draft_expired(payload,now):
    try:return (now-datetime.fromisoformat(payload['automation']['generated_at'])).total_seconds()>DRAFT_MAX_AGE_SECONDS
    except (KeyError,TypeError,ValueError):return False

def release_expired_draft(db,day,now,payload,fetch):
    """Free the day held by an expired, never-published draft so a fresh one can be generated.

    Every filter requires status=draft plus an age or exact-revision match, so a
    published edition, active work or a newer draft can never be removed.
    """
    from datetime import timedelta
    from urllib.parse import urlencode
    if payload.get('edition_date')!=day or not draft_expired(payload,now):raise ValueError('Only an expired current-day draft may be released')
    headers={**db.headers,'Prefer':'return=representation'}
    cutoff=(now-timedelta(seconds=DRAFT_MAX_AGE_SECONDS)).isoformat()
    # Log first: if the second request fails, the next run sees the draft and resumes here.
    fetch(db.url+'generation_logs?'+urlencode({'edition_date':'eq.'+day,'status':'eq.draft','started_at':'lt.'+cutoff}),headers=headers,method='DELETE')
    fetch(db.url+'editions?'+urlencode({'edition_date':'eq.'+day,'status':'eq.draft','payload->automation->>generated_at':'eq.'+payload['automation']['generated_at']}),headers=headers,method='DELETE')
    print('Expired unpublished draft released; generating a fresh edition with every source and audit check.',flush=True)

def resume_photo_draft(payload,db,day,now,previous,config,fetch):
    from backend.photos import validate_required
    from backend.media_review import body_digest
    from backend.schema import validate_storage_text
    from urllib.parse import urlencode
    if payload.get('edition_date')!=day or not completed_audit(payload):raise ValueError('Only a current audited private draft may resume')
    stamp=payload['automation']['generated_at'];age=(now-datetime.fromisoformat(stamp)).total_seconds()
    if not 0<=age<=DRAFT_MAX_AGE_SECONDS:raise ValueError('Audited draft expired; review before replacing it')
    if config.get('publish_text_first',False):
        validate_storage_text(payload)
        db.rpc('publish_reviewed_edition',{'p_day':day})
        rows=fetch(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload',headers=db.headers)
        if not rows or rows[0]['payload']!=payload:raise ValueError('Text-first publication could not be verified')
        return copy.deepcopy(payload)
    edition=copy.deepcopy(payload);before=body_digest(edition)
    if not config.get('publish_text_first',False):
        attach_photos(edition,edition['sources'],fetch,config['max_photo_lookups'],used_images=previous.get('used_images',[]),preserve_existing=True)
        coverage=validate_required(edition,previous)
    else:coverage={'status':'optional','policy':'text-first'}
    if body_digest(edition)!=before:raise ValueError('Photo retry changed audited content')
    for section in edition['sections']:
        for article in section['items']:
            article.pop('photo_query',None);article.pop('photo_context_query',None);article.pop('evidence_quotes',None)
    edition['automation']['photos']={'status':'optional' if config.get('publish_text_first') else 'complete_for_required','required_coverage':coverage,'checked_at':now.isoformat()}
    validate_storage_text(edition)
    filters=urlencode({'edition_date':'eq.'+day,'status':'eq.draft','payload->automation->>generated_at':'eq.'+stamp})
    changed=fetch(db.url+'editions?'+filters,data={'payload':edition},headers={**db.headers,'Prefer':'return=representation'},method='PATCH')
    if not isinstance(changed,list) or len(changed)!=1:raise ValueError('Private draft changed; refusing to overwrite it')
    db.rpc('publish_reviewed_edition',{'p_day':day})
    rows=fetch(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=payload',headers=db.headers)
    if not rows or rows[0]['payload']!=edition:raise ValueError('Resumed draft publication could not be verified')
    return edition

def main():
    from backend.pipeline import Database,request,generate
    parser=argparse.ArgumentParser();parser.add_argument('--retry-failed',action='store_true');parser.add_argument('--test-live',action='store_true');parser.add_argument('--test-persistence',action='store_true');parser.add_argument('--refresh-today',action='store_true');parser.add_argument('--prepare-only',action='store_true');args=parser.parse_args()
    config=json.loads((ROOT/'config.json').read_text());now=datetime.now(PARIS);day=now.date().isoformat();db=Database();token=str(uuid.uuid4())
    rows=request(db.url+'editions?select=edition_date,published_at,payload,status&status=eq.published&order=edition_date.desc&limit=30',headers=db.headers)
    previous=extend_history(history(rows),ROOT.parent/'frontend/public/data/history.json');current=next((r for r in rows if r['edition_date']==day),None)
    from backend.publication_state import needs_topup
    topup=False
    if not args.test_live and current and not args.refresh_today:
        if args.prepare_only or not config.get('auto_publish') or not needs_topup(current,now):
            print('Already published for '+day+'; duplicate run makes no AI calls');return
        logs=request(db.url+'generation_logs?edition_date=eq.'+day+'&select=status,started_at,error',headers=db.headers)
        started=datetime.fromisoformat(logs[0]['started_at'].replace('Z','+00:00')) if logs else None
        from backend.retries import attempt_spacing,cooldown_minutes
        if started and (now-started).total_seconds()<cooldown_minutes(logs[0],attempt_spacing(now,config.get('min_retry_minutes',28)))*60:
            print('SKIP: partial edition is live; next attempt to complete it waits for the cooldown.');return
        topup=True;print('TOP-UP: the live edition is incomplete; looking only for verified additions.',flush=True)
    # Draft reuse precedes reservation recovery and every possible model call.
    if not args.test_live and not args.refresh_today and not topup:
        draft=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.draft&select=payload',headers=db.headers)
        if draft:
            payload=draft[0]['payload']
            if payload.get('automation',{}).get('status')!='validated' or not completed_audit(payload):
                raise SystemExit('SKIP: existing draft lacks a completed audit; refusing duplicate AI generation or unsafe publication')
            if draft_expired(payload,now):
                # Never publish stale content, and never let it block the rest of the day.
                release_expired_draft(db,day,now,payload,request)
            else:
                if args.prepare_only:
                    print('SKIP: audited draft already prepared; no new AI calls.');return
                if not config.get('auto_publish'):raise SystemExit('SKIP: automatic publication disabled; draft retained')
                resume_photo_draft(payload,db,day,now,previous,config,request)
                print('REUSED audited prepared edition; published with zero new AI calls.');return
    claimed=False
    if args.retry_failed and not args.test_live and not topup:
        from backend.retries import attempt_spacing,recover_retry_slot,RetryDeferred
        # Only an explicit repository-owner manual retry may bypass the cooldown.
        # Watchdog/cron/fallback dispatches always retain the normal cost limit.
        operator=os.environ.get('OPERATOR_RETRY')=='true'
        if operator:print('OPERATOR RETRY: explicit owner request; one retry may bypass the failed-attempt cooldown. AI call cap and database lock remain enforced.')
        try:recover_retry_slot(db,day,now,request,min_retry_minutes=0 if operator else attempt_spacing(now,config.get('min_retry_minutes',28)))
        except RetryDeferred as exc:
            print('SKIP: '+str(exc)+'; later scheduled recovery remains enabled.');return
    if not args.test_live:
        claim='claim_refresh' if (args.refresh_today or topup) and current else 'claim_generation'
        if not db.rpc(claim,{'p_day':day,'p_token':token}):
            if topup:
                print('SKIP: another publication is active; the live edition stays unchanged.');return
            draft=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.draft&select=payload',headers=db.headers)
            if draft and draft[0]['payload'].get('automation',{}).get('status')=='validated' and completed_audit(draft[0]['payload']) and config.get('auto_publish'):
                if args.prepare_only:
                    print('Audited draft already prepared privately; no duplicate AI calls or early publication.');return
                resume_photo_draft(draft[0]['payload'],db,day,now,previous,config,request)
                print('Resumed audited private draft and published the edition; zero new AI calls.');return
            raise SystemExit('SKIP: generation already reserved by another runner; no duplicate AI request; later recovery will check delivery')
        claimed=True
    def audit(edition,evidence,day,config,previous):
        extra='EVIDENCE AUDIT: Check every sentence in this draft against its cited evidence. Correct or remove unsupported claims, figures, conclusions, dates, units and entities. Invalid articles may already have been discarded; _validation_notes explains why. Do not restore discarded unsupported claims. Fill missing slots using distinct supported evidence and retain the mandatory minimum counts. World Today MUST cover at least FOUR distinct named regions excluding Global; use the location of the principal event rather than its potential worldwide impact. Every current-news story needs allowed_current_news=true evidence. Check that facts are interesting and true to evidence, startup entities actually are startups, and vocabulary is useful and not repeated. Review publisher identity, author, publication date, source scope, sponsorship and whether the evidence is primary reporting or analysis. Newsletters marked requires_corroboration cannot support a claim alone; another retrieved publisher must actually support that claim. platform_references are public links reported by the cited publisher, not post contents independently retrieved or verified. Do not infer credibility from follower counts or verification badges, and do not claim access to private, paid or unread material. Do not simply approve the prior response. Return the corrected COMPLETE edition JSON, with source IDs and quotation indices.\nDRAFT: '+json.dumps(edition,ensure_ascii=False)
        return generate(evidence,day,config,previous,extra_prompt=extra)
    validated_content=None
    def retain_content(payload):
        nonlocal validated_content
        validated_content=payload
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/audited-content.json').write_text(json.dumps({'status':'audited_content','edition':payload},indent=2))
    try:
        research_fn=None
        if config.get('discovery',{}).get('enabled'):
            from backend.discovery import research as discover
            from backend.pipeline import model_request
            research_fn=lambda seed,now,previous,cfg,req:discover(seed,now,previous,cfg,req,model_request)
        edition,evidence,usage=run_pipeline(config,day,now,previous,request,generate,audit,research_fn,on_validated=None if topup else retain_content,topup=topup)
        if topup:
            edition,added=merge_additions(current['payload'],edition)
            if not added:
                db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':'Top-up found no verified addition; live edition unchanged'})
                print('TOP-UP: nothing new passed every check; live edition unchanged.');return
            print('TOP-UP: '+str(len(added))+' verified items added; existing text unchanged.',flush=True)
        Path('artifacts').mkdir(exist_ok=True)
        # Do not publish full evidence or private credentials as public repository files/artifacts.
        result={'status':'validated_test' if args.test_live else 'validated_candidate','base_publication':current['published_at'] if current else None,'edition':edition,'usage':usage}
        Path('artifacts/automation-result.json').write_text(json.dumps(result,indent=2))
        if args.prepare_only:
            db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':usage,'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
            print('AUDITED EDITION PREPARED PRIVATELY '+day+'; morning publisher will release it without another AI call.');return
        if args.test_live:
            print('LIVE TEST PASSED: fresh retrieval → Gemini → separate content/source audit → deterministic validation → licensed photos')
            if args.test_persistence:
                # A rolled-back transaction checks the actual production save/publish RPCs without changing public content.
                print('Persistence test requires installed test_automation_transaction RPC')
                result=db.rpc('test_automation_transaction',{'p_payload':edition})
                if not result:raise ValueError('Persistence transaction test failed')
                print('DATABASE PUBLICATION TRANSACTION TEST PASSED (rolled back; no public changes)')
            return
        if not config.get('auto_publish'):raise ValueError('Automatic publication disabled')
        if not completed_audit(edition):raise ValueError('A completed content/source audit is required before automatic publication')
        if (args.refresh_today or topup) and current:
            db.rpc('publish_refresh',{'p_day':day,'p_token':token,'p_expected_published_at':current['published_at'],'p_payload':edition,'p_usage':usage,'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
        else:
            db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':usage,'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
            db.rpc('publish_reviewed_edition',{'p_day':day})
        published=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=edition_date',headers=db.headers)
        if not published:raise ValueError('Publication not visible after saving')
        result['status']='published';Path('artifacts/automation-result.json').write_text(json.dumps(result,indent=2))
        print('AUTO-PUBLISHED '+day+' — all five reader sections present; '+str(usage['photos'])+' photos')
    except Exception as exc:
        import traceback
        frames=traceback.extract_tb(exc.__traceback__)
        print('Failure locations: '+', '.join(Path(f.filename).name+':'+str(f.lineno)+' '+f.name for f in frames[-4:]),file=sys.stderr)
        if claimed:
            if validated_content is not None and not current:
                try:
                    from backend import pipeline
                    db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':validated_content,'p_usage':{'calls':pipeline._model_call_count,'status':'photos_pending'},'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
                    print('Audited content retained privately; next recovery resumes publication without another AI generation.',flush=True)
                except Exception:pass
            try:db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':type(exc).__name__+': '+(str(exc)[:160] if isinstance(exc,ValueError) else 'HTTP '+str(exc.code) if hasattr(exc,'code') else 'request failed')})
            except Exception:pass
        if topup:
            print('TOP-UP FAILED: '+type(exc).__name__+'; the live edition is unchanged and stays online.',file=sys.stderr);return
        print('AUTOMATION FAILED: '+type(exc).__name__+': '+(str(exc)[:250] if isinstance(exc,ValueError) else str(getattr(exc,'code','request failed')))+'; last successful edition preserved',file=sys.stderr)
        raise SystemExit(1)
if __name__=='__main__':main()
