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
