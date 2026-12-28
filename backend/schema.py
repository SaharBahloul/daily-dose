"""Provider JSON schema; semantic and source checks remain separate."""
STR={'type':'string'}
ARTICLE={'type':'object','properties':{
 'id':STR,'category':STR,'headline':STR,'summary':STR,'context':STR,'why_it_matters':STR,
 'event_date':{'type':['string','null']},'region':STR,'photo_query':STR,'photo_context_query':STR,
 'term':STR,'translation':STR,'example':STR,'usage_context':STR,'synonyms':STR,'common_mistake':STR,
 'source_ids':{'type':'array','items':STR},
 'evidence_quotes':{'type':'array','items':{'type':'object','properties':{'source_id':STR,'quote':STR},'required':['source_id','quote']}}
},'required':['id','category','headline','summary','context','why_it_matters','event_date','photo_query','source_ids','evidence_quotes']}
EDITION={'type':'object','properties':{'edition_date':STR,'sections':{'type':'array','minItems':7,'maxItems':7,'items':{'type':'object','properties':{'name':{'type':'string','enum':['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']},'items':{'type':'array','items':ARTICLE}},'required':['name','items']}}},'required':['edition_date','sections']}


def prepare_evidence(evidence):
    import re
    for source in evidence:
        candidates=[]
        for sentence in re.split(r'(?<=[.!?])\s+',source['text']):
            words=list(re.finditer(r'\S+',sentence))
            if len(words)<3:continue
            quote=sentence[:words[min(len(words),25)-1].end()]
            if quote and quote in source['text']:candidates.append(quote)
            if len(candidates)>=8:break
        if not candidates:raise ValueError('Source lacks a usable quote candidate')
        source['quote_candidates']=(candidates+[candidates[-1]]*8)[:8]
    return evidence

def with_evidence(evidence):
    import copy
    prepare_evidence(evidence)
    schema=copy.deepcopy(EDITION)
    properties=schema['properties']['sections']['items']['properties']['items']['items']['properties']
    # Keep the provider grammar small. Membership is checked locally against
    # retrieved evidence; large repeated enums inflate constrained decoding.
    article=schema['properties']['sections']['items']['properties']['items']['items']
    # One canonical citation representation, rather than two independently
    # generated lists that can disagree. Python derives source_ids from quotes.
    properties.pop('source_ids')
    for field in ['id','category','headline','summary','why_it_matters']:
        properties[field]={'type':'string','minLength':1}
    properties['summary']={'type':'string','minLength':35}
    article['required']=list(properties)
    article['additionalProperties']=False
    # Bounded indices avoid a huge enum of quoted text in the provider schema.
    properties['evidence_quotes']['items']={'type':'object','properties':{'source_id':STR,'quote_index':{'type':'integer','minimum':0,'maximum':7}},'required':['source_id','quote_index']}
    properties['evidence_quotes']['minItems']=1
    # Fixed keys prevent omitted/duplicate sections without relying on an
    # enum in a variable array. The reader still receives its original array.
    names=EDITION['properties']['sections']['items']['properties']['name']['enum']
    sections={}
    vocabulary={'term','translation','example','usage_context','synonyms','common_mistake'}
    for name in names:
        fields={key:value for key,value in properties.items() if (key not in vocabulary or name=='English Vocabulary') and (key!='region' or name=='World Today') and (key not in ('photo_query','photo_context_query') or name!='English Vocabulary')}
        sections[name]={'type':'array','items':{'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}}
        if name in ('World Today','Startup Radar','Emerging Trends','Career Intelligence'):fields['summary']={**fields['summary'],'description':'Self-contained explanation of 80 to 140 words (several full sentences) using only the cited evidence; shorter only when that evidence is short'}
        if name=='Startup Radar':fields['event_date']={'type':'string','pattern':r'^\d{4}-\d{2}-\d{2}$'}
        # Vocabulary definitions are educational language knowledge tied to
        # retrieved usage. Generate eight candidates so invalid-item filtering can retain
        # the publication minimum of five without repeating learned terms.
        if name=='English Vocabulary':sections[name].update(minItems=8,maxItems=8)
    schema['properties']['sections']={'type':'object','properties':sections,'required':names,'additionalProperties':False}
    schema['additionalProperties']=False
    return schema

def resolve_quotes(edition,evidence,isolate_invalid=False):
    """Resolve citations. isolate_invalid strips every citation from an item with
    a bad one, so per-item validation discards that item, never publishes it."""
    import html
    if not isinstance(edition,dict):raise ValueError('AI edition is not a JSON object')
    if isinstance(edition.get('sections'),dict):
        names=EDITION['properties']['sections']['items']['properties']['name']['enum']
        if set(edition['sections'])!=set(names):raise ValueError('Missing or unknown editorial section')
        edition['sections']=[{'name':name,'items':edition['sections'][name]} for name in names]
    sources={s['id']:s for s in evidence}
    for section in edition.get('sections',[]):
        for article in section.get('items',[]):
            for field in ['headline','summary','context','why_it_matters','photo_query','photo_context_query','term','translation','example','usage_context','synonyms','common_mistake']:
                if isinstance(article.get(field),str):article[field]=html.unescape(article[field])
            try:
                if not article.get('evidence_quotes'):raise ValueError('No retrieved citations')
                article['source_ids']=list(dict.fromkeys(q.get('source_id') for q in article['evidence_quotes']))
                for citation in article.get('evidence_quotes',[]):
                    index=citation.get('quote_index');source=sources.get(citation.get('source_id'))
                    if type(index) is not int or source is None or not 0<=index<len(source.get('quote_candidates',[])):raise ValueError('Invalid retrieved quotation index')
                    citation['quote']=source['quote_candidates'][index]
            except ValueError as exc:
                if not isolate_invalid:raise
                print('Item set aside: '+str(exc),flush=True)
                article['source_ids']=[];article['evidence_quotes']=[]
    return edition

def validate_storage_text(value,path='edition'):
    """Reject invalid PostgreSQL/reader text before calling publication RPCs."""
    if isinstance(value,str):
        if any(ord(c)==0 or 0xd800<=ord(c)<=0xdfff or ord(c)==0xfffd for c in value):raise ValueError('Invalid Unicode text at '+path+'; write French accents using named HTML entities, never null characters or surrogate escapes')
    elif isinstance(value,dict):
        for key,item in value.items():
            validate_storage_text(key,path+'.[key]')
            validate_storage_text(item,path+'.'+str(key))
    elif isinstance(value,list):
        for index,item in enumerate(value):validate_storage_text(item,path+'['+str(index)+']')
