"""Provider JSON schema; semantic and source checks remain separate."""
STR={'type':'string'}
ARTICLE={'type':'object','properties':{
 'id':STR,'category':STR,'headline':STR,'summary':STR,'context':STR,'why_it_matters':STR,
 'event_date':{'type':['string','null']},'region':STR,'photo_query':STR,
 'term':STR,'translation':STR,'example':STR,'usage_context':STR,'synonyms':STR,'common_mistake':STR,
 'source_ids':{'type':'array','items':STR},
 'evidence_quotes':{'type':'array','items':{'type':'object','properties':{'source_id':STR,'quote':STR},'required':['source_id','quote']}}
},'required':['id','category','headline','summary','context','why_it_matters','event_date','photo_query','source_ids','evidence_quotes']}
EDITION={'type':'object','properties':{'edition_date':STR,'sections':{'type':'array','minItems':7,'maxItems':7,'items':{'type':'object','properties':{'name':{'type':'string','enum':['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']},'items':{'type':'array','items':ARTICLE}},'required':['name','items']}}},'required':['edition_date','sections']}


def with_evidence(evidence):
    import copy,re
    schema=copy.deepcopy(EDITION)
    quotes=[]
    for source in evidence:
        candidates=[]
        for sentence in re.split(r'(?<=[.!?])\s+',source['text']):
            words=list(re.finditer(r'\S+',sentence))
            if len(words)<3:continue
            quote=sentence[:words[min(len(words),25)-1].end()]
            if quote and quote in source['text']:candidates.append(quote)
            if len(candidates)>=8:break
        if not candidates:raise ValueError('Source lacks a usable quote candidate')
        source['quote_candidates']=candidates
        quotes.extend(candidates)
    properties=schema['properties']['sections']['items']['properties']['items']['items']['properties']
    ids=[s['id'] for s in evidence]
    for source in evidence:
        source['quote_candidates']=(source['quote_candidates']+[source['quote_candidates'][-1]]*8)[:8]
    # Keep the provider grammar small. Membership is checked locally against
    # retrieved evidence; large repeated enums inflate constrained decoding.
    schema['properties']['sections']['items']['properties']['items']['items']['required']=list(properties)
    # Bounded indices avoid a huge enum of quoted text in the provider schema.
    properties['evidence_quotes']['items']={'type':'object','properties':{'source_id':STR,'quote_index':{'type':'integer','minimum':0,'maximum':7}},'required':['source_id','quote_index']}
    return schema

def resolve_quotes(edition,evidence):
    if not isinstance(edition,dict):raise ValueError('AI edition is not a JSON object')
    sources={s['id']:s for s in evidence}
    for section in edition.get('sections',[]):
        for article in section.get('items',[]):
            for citation in article.get('evidence_quotes',[]):
                index=citation.get('quote_index');source=sources.get(citation.get('source_id'))
                if type(index) is not int or source is None or not 0<=index<len(source.get('quote_candidates',[])):raise ValueError('Invalid retrieved quotation index')
                citation['quote']=source['quote_candidates'][index]
    return edition
