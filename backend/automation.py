"""Shared daily generation, a separate evidence audit, quality gates and atomic publication."""
import argparse, copy, json, os, re, sys, uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from backend.retrieval import attach_photos,collect_sources,safe_url
ROOT=Path(__file__).parent
PARIS=ZoneInfo('Europe/Paris')

def budget(evidence,previous,config):
    # Reserve room for instructions and the correction/audit prompt, not just feed text.
    remaining=config['max_input_chars']-len((ROOT/'prompt.txt').read_text())-len(json.dumps(previous))-72000
    selected=[]
    # Reserve distinct reference candidates for the two facts; a long article
    # must not crowd the entire reference pool out of a finite model budget.
    references=[r for r in evidence if r.get('kind')=='fact'][:2]
    priority={r['id'] for r in references}
    ordered=references+[r for r in evidence if r['id'] not in priority]
    for original in ordered:
        row=copy.deepcopy(original)
        row['text']=row['text'][:3500]
        from backend.schema import prepare_evidence
        prepare_evidence([row])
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

def quality(edition,evidence,day,config,previous=None):
    from backend.pipeline import validate
    from backend.schema import validate_storage_text
    validate_storage_text(edition)
    validate(edition,evidence,day,config.get('minimum_articles',15))
    counts=[len(s['items']) for s in edition['sections']]
    if counts[0]<5 or counts[1]<4 or counts[2]<1 or counts[3]<1 or not 5<=counts[5]<=8 or counts[6]!=2:raise ValueError('Incomplete required sections: '+str(counts))
    if counts[0]>7 or counts[1]>5:raise ValueError('Editorial quota exceeded')
    sources={s['id']:s for s in evidence};regions=set();world_publishers=set();seen={}
    for section in edition['sections']:
        for a in section['items']:
            if not isinstance(a.get('summary'),str) or len(a['summary'])<35:raise ValueError('Explanation too short')
            headline=re.sub(r'\W+','',a['headline'].casefold())
            if headline in seen:raise ValueError('Duplicate headline '+repr(a['headline'])+' in '+a['id']+' and '+seen[headline]+'. Replace one with a distinct supported topic')
            seen[headline]=a['id']
            if any(not safe_url(sources[r]['url']) for r in a['source_ids']):raise ValueError('Unsafe source URL')
            if section['name']=='World Today':
                if a.get('region') not in ['Europe','Africa','Asia','Middle East','North America','Latin America','Global']:raise ValueError('Missing world region')
                regions.add(a['region']);world_publishers.update(sources[r]['publisher'] for r in a['source_ids'])
                if not any(sources[r].get('kind')=='world' and 0<=(datetime.fromisoformat(day).date()-datetime.fromisoformat(sources[r]['published_at']).astimezone(PARIS).date()).days<2 for r in a['source_ids']):raise ValueError('News lacks fresh world evidence for '+a['id'])
            if section['name']=='Startup Radar' and not any(sources[r].get('kind') in ['startup','innovation'] for r in a['source_ids']):raise ValueError('Startup lacks startup evidence')
            if section['name']=='English Vocabulary':
                for f in ['term','translation','example','usage_context']:
                    if not isinstance(a.get(f),str) or not a[f].strip():raise ValueError('Missing vocabulary '+f)
    if len(regions-{'Global'})<config.get('min_world_regions',3):raise ValueError('Insufficient regional diversity: need '+str(config.get('min_world_regions',3))+' distinct named regions, currently '+', '.join(sorted(regions))+'. Global does not count as a named region')
    if previous:
        old_facts={t.casefold() for t in previous.get('fact_headlines',[])}
        if any(a['headline'].casefold() in old_facts for a in edition['sections'][6]['items']):raise ValueError('Repeated fact')
        old_terms={t.casefold() for t in previous.get('terms',[])}
        current=[a['term'].casefold() for a in edition['sections'][5]['items']]
        if len(set(current))!=len(current):raise ValueError('Duplicate vocabulary')
        if any(t in old_terms for t in current):raise ValueError('Repeated vocabulary requires intentional revision policy')
    # Preserve rights/attribution, not the source's full text, in the public snapshot.
    edition['sources']=[{k:s.get(k,'') for k in ['id','publisher','url','published_at','author','license','license_url','title','date_kind','kind']} for s in evidence if s['id'] in {r for sec in edition['sections'] for a in sec['items'] for r in a['source_ids']}]
    edition['automation']={'status':'validated','generated_at':datetime.now(PARIS).isoformat(),'limitations':'AI-assisted explanations; automated checks and a separate evidence audit reduce errors but do not prove every claim.'}
    return edition

def supported_draft(edition,evidence,day):
    """Discard invalid articles, never alter their claims or relax edition gates."""
    from backend.pipeline import validate,SECTIONS
    from backend.schema import validate_storage_text
    draft=normalize_sections(copy.deepcopy(edition));notes=[];ids=set();headlines=set()
    draft.pop('_validation_notes',None)
    for section in draft['sections']:
        kept=[]
        for item in section['items']:
            try:
                validate_storage_text(item)
                single={'edition_date':draft['edition_date'],'sections':[{'name':name,'items':[item] if name==section['name'] else []} for name in SECTIONS]}
                validate(single,evidence,day,minimum=0,_article_only=True)
                key=re.sub(r'\W+','',item['headline'].casefold())
                if item['id'] in ids or key in headlines:raise ValueError('Duplicate article ID or headline')
                if section['name']=='English Vocabulary' and any(not isinstance(item.get(f),str) or not item[f].strip() for f in ['term','translation','example','usage_context']):raise ValueError('Incomplete vocabulary')
                ids.add(item['id']);headlines.add(key);kept.append(item)
            except (ValueError,TypeError,KeyError) as exc:
                label=item.get('id','unknown') if isinstance(item,dict) else 'invalid item'
                notes.append(section['name']+' / '+label+': '+str(exc))
        section['items']=kept
    if notes:print('Discarded unsupported/incomplete items: '+str(len(notes)),flush=True)
    return draft,notes

def run_pipeline(config,day,now,previous,request,generate,audit):
    collected=collect_sources(config,now,request)
    for row in collected:
        age=(datetime.fromisoformat(day).date()-datetime.fromisoformat(row['published_at']).astimezone(PARIS).date()).days
        row['allowed_current_news']=row.get('kind')=='world' and 0<=age<2
        row['allowed_startup_report']=row.get('kind') in ('startup','innovation') and 0<=age<7
    evidence=budget(collected,previous,config)
    kinds={}
    for row in evidence:kinds[row['kind']]=kinds.get(row['kind'],0)+1
    print('Retrieved evidence:',json.dumps(kinds),'publishers:',len({e['publisher'] for e in evidence}))
    if kinds.get('world',0)<5 or kinds.get('startup',0)+kinds.get('innovation',0)<4:raise ValueError('Insufficient fresh world/startup evidence')
    raw,usage1=generate(evidence,day,config,previous)
    raw,discarded=supported_draft(raw,evidence,day)
    if discarded:raw['_validation_notes']=discarded
    # Always do an independent checking pass; it can correct unsupported prose, but not invent evidence.
    reviewed,usage2=audit(raw,evidence,day,config,previous)
    reviewed,discarded=supported_draft(reviewed,evidence,day)
    repair_usage={}
    try:
        edition=quality(normalize_sections(reviewed),evidence,day,config,previous)
    except ValueError as first_error:
        from backend import pipeline
        if pipeline._model_call_count and pipeline._model_call_count<config['max_calls']:
            print('One bounded correction for: '+str(first_error),flush=True)
            repair='CORRECTION: Fix this deterministic validation failure without adding unsupported facts: '+str(first_error)+'. Discarded invalid items: '+json.dumps(discarded)+'. Do not restore unsupported claims from discarded items. Fill missing slots with distinct genuinely supported topics. Every World Today item MUST cite a source with allowed_current_news=true. World Today MUST cover at least FOUR distinct named regions, excluding Global. Assign the region where the principal reported event occurs, not its potential worldwide impact. Every Startup Radar item MUST cite allowed_startup_report=true. Keep the required minimum coverage; replace stale stories using the fresh evidence. Return the complete seven-section edition JSON. DRAFT: '+json.dumps(reviewed,ensure_ascii=False)
            reviewed,repair_usage=generate(evidence,day,config,previous,extra_prompt=repair)
            reviewed,discarded=supported_draft(reviewed,evidence,day)
        try:
            edition=quality(normalize_sections(reviewed),evidence,day,config,previous)
        except ValueError:
            Path('artifacts').mkdir(exist_ok=True)
            Path('artifacts/validation-diagnostic.json').write_text(json.dumps({'error':str(first_error),'counts':{s.get('name','unknown'):len(s.get('items',[])) for s in (reviewed.get('sections',[]) if isinstance(reviewed,dict) else [])},'source_count':len(evidence)},indent=2))
            raise
    except TypeError as exc:
        Path('artifacts').mkdir(exist_ok=True)
        Path('artifacts/validation-diagnostic.json').write_text(json.dumps({'error':str(exc),'counts':{s.get('name','unknown'):len(s.get('items',[])) for s in (reviewed.get('sections',[]) if isinstance(reviewed,dict) else [])},'source_count':len(evidence)},indent=2))
        raise
    print('Content validation passed; attaching licensed photographs',flush=True)
    attach_photos(edition,evidence,request,config.get('max_photo_lookups',12))
    photo_sections=sum(any(a.get('image') for a in s['items']) for s in edition['sections'] if s['name']!='English Vocabulary')
    photos=sum(bool(a.get('image')) for s in edition['sections'] for a in s['items'])
    if photos<3 or photo_sections<2:raise ValueError('Insufficient licensed subject photographs: '+str(photos)+' placements across '+str(photo_sections)+' sections')
    from backend import pipeline
    for section in edition['sections']:
        for article in section['items']:
            article.pop('evidence_quotes',None)
            article.pop('photo_query',None)
    usage={'calls':pipeline._model_call_count or 2,'generation':usage1,'evidence_audit':usage2,'bounded_correction':repair_usage,'photos':photos,'source_counts':kinds}
    from backend.schema import validate_storage_text
    validate_storage_text(edition)
    return edition,evidence,usage

def main():
    from backend.pipeline import Database,request,generate
    parser=argparse.ArgumentParser();parser.add_argument('--retry-failed',action='store_true');parser.add_argument('--test-live',action='store_true');parser.add_argument('--test-persistence',action='store_true');args=parser.parse_args()
    config=json.loads((ROOT/'config.json').read_text());now=datetime.now(PARIS);day=now.date().isoformat();db=Database();token=str(uuid.uuid4())
    rows=request(db.url+'editions?select=edition_date,payload,status&status=eq.published&order=edition_date.desc&limit=30',headers=db.headers)
    previous={'headlines':[a['headline'] for row in rows[:7] for s in row['payload']['sections'] for a in s['items']], 'fact_headlines':[a['headline'] for row in rows for s in row['payload']['sections'] if s['name']=='Two Facts of the Day' for a in s['items']], 'terms':[a.get('term','') for row in rows for s in row['payload']['sections'] if s['name']=='English Vocabulary' for a in s['items']]}
    if not args.test_live and any(r['edition_date']==day for r in rows):
        print('Already published for '+day+'; duplicate run makes no AI calls');return
    claimed=False
    if args.retry_failed and not args.test_live:
        request(db.url+'generation_logs?edition_date=eq.'+day+'&status=eq.failed',headers=db.headers,method='DELETE')
    if not args.test_live:
        if not db.rpc('claim_generation',{'p_day':day,'p_token':token}):
            draft=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.draft&select=payload',headers=db.headers)
            if draft and draft[0]['payload'].get('automation',{}).get('status')=='validated' and config.get('auto_publish'):
                db.rpc('publish_reviewed_edition',{'p_day':day});print('Resumed publication of previously validated automated draft');return
            raise SystemExit('Generation already reserved; no duplicate AI request')
        claimed=True
    def audit(edition,evidence,day,config,previous):
        extra='EVIDENCE AUDIT: Independently check every sentence in this draft against its cited evidence. Correct or remove unsupported claims, figures, conclusions, dates, units and entities. Invalid articles may already have been discarded; _validation_notes explains why. Do not restore discarded unsupported claims. Fill missing slots using distinct supported evidence and retain the mandatory minimum counts. World Today MUST cover at least FOUR distinct named regions excluding Global; use the location of the principal event rather than its potential worldwide impact. Every current-news story needs allowed_current_news=true evidence. Check that facts are interesting and true to evidence, startup entities actually are startups, and vocabulary is useful and not repeated. Do not simply approve the prior response. Return the corrected COMPLETE edition JSON, with source IDs and quotation indices.\nDRAFT: '+json.dumps(edition,ensure_ascii=False)
        return generate(evidence,day,config,previous,extra_prompt=extra)
    try:
        edition,evidence,usage=run_pipeline(config,day,now,previous,request,generate,audit)
        Path('artifacts').mkdir(exist_ok=True)
        # Do not publish full evidence or private credentials as public repository files/artifacts.
        Path('artifacts/automation-result.json').write_text(json.dumps({'status':'validated_test' if args.test_live else 'published','edition':edition,'usage':usage},indent=2))
        if args.test_live:
            print('LIVE TEST PASSED: fresh retrieval → Gemini → independent evidence audit → deterministic validation → licensed photos')
            if args.test_persistence:
                # A rolled-back transaction checks the actual production save/publish RPCs without changing public content.
                print('Persistence test requires installed test_automation_transaction RPC')
                result=db.rpc('test_automation_transaction',{'p_payload':edition})
                if not result:raise ValueError('Persistence transaction test failed')
                print('DATABASE PUBLICATION TRANSACTION TEST PASSED (rolled back; no public changes)')
            return
        db.rpc('save_generation',{'p_day':day,'p_token':token,'p_payload':edition,'p_usage':usage,'p_provider':os.environ['AI_PROVIDER'],'p_model':os.environ['AI_MODEL']})
        if not config.get('auto_publish'):raise ValueError('Automatic publication disabled')
        db.rpc('publish_reviewed_edition',{'p_day':day})
        published=request(db.url+'editions?edition_date=eq.'+day+'&status=eq.published&select=edition_date',headers=db.headers)
        if not published:raise ValueError('Publication not visible after saving')
        print('AUTO-PUBLISHED '+day+' — all five reader sections validated; '+str(usage['photos'])+' photos')
    except Exception as exc:
        import traceback
        frames=traceback.extract_tb(exc.__traceback__)
        print('Failure locations: '+', '.join(Path(f.filename).name+':'+str(f.lineno)+' '+f.name for f in frames[-4:]),file=sys.stderr)
        if claimed:
            try:db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':type(exc).__name__+': '+(str(exc)[:160] if isinstance(exc,ValueError) else 'request failed')})
            except Exception:pass
        print('AUTOMATION FAILED: '+type(exc).__name__+': '+(str(exc)[:250] if isinstance(exc,ValueError) else str(getattr(exc,'code','request failed')))+'; last successful edition preserved',file=sys.stderr)
        raise SystemExit(1)
if __name__=='__main__':main()
