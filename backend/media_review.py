"""Apply an operator-reviewed photo correction without changing validated prose."""
import copy,hashlib,json
from pathlib import Path
from backend.freshness import photo_id
from backend.retrieval import safe_url

def body_digest(edition):
    body=copy.deepcopy(edition)
    for section in body['sections']:
        for article in section['items']:article.pop('image',None)
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

def apply_review(edition,review,request,used_images):
    if review['edition_date']!=edition['edition_date'] or review['body_digest']!=body_digest(edition):raise ValueError('Photo review does not match this validated edition')
    result=copy.deepcopy(edition);seen=set(used_images);ids={a['id'] for s in result['sections'] for a in s['items']}
    if set(review['photos'])-ids:raise ValueError('Photo review contains unknown articles')
    for section in result['sections']:
        for article in section['items']:
            article.pop('image',None)
            photo=review['photos'].get(article['id'])
            if not photo:continue
            if photo_id(photo) in seen:raise ValueError('Reviewed photograph was already used')
            if not safe_url(photo['url'],('wikimedia.org',)) or not safe_url(photo['source_url'],('commons.wikimedia.org',)) or not photo.get('credit') or not photo.get('caption') or not (photo['license'].startswith('CC BY') or photo['license'] in ('CC0','Public domain')):raise ValueError('Invalid reviewed photo metadata')
            request(photo['url'],headers={'User-Agent':'DailyDose/1.0'},method='HEAD',timeout=15)
            article['image']=copy.deepcopy(photo);seen.add(photo_id(photo))
    if body_digest(result)!=review['body_digest']:raise ValueError('Photo review changed validated prose')
    return result
