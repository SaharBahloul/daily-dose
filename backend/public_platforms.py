"""Public RSS evidence and social permalinks cited by permitted publishers.

LinkedIn/X pages, account timelines and unofficial scraping proxies are never
fetched here. A referenced post URL is a lead, not independently read evidence.
"""
import re,urllib.parse
from html.parser import HTMLParser

PAID_MARKERS=re.compile(r'this (?:post|publication) is for paid subscribers|subscribe to continue reading|continue reading with a paid|class=[\"\'][^\"\']*\bpaywall\b',re.I)

def social_reference(value):
    from backend.retrieval import safe_url
    if not isinstance(value,str) or not safe_url(value):return None
    p=urllib.parse.urlsplit(value);host=p.hostname.lower().removeprefix('www.');path=p.path.rstrip('/')
    if host in ('twitter.com','x.com') and re.fullmatch(r'/(?:[A-Za-z0-9_]{1,15}/status|i/web/status)/[0-9]{8,25}',path):
        return {'platform':'X','url':'https://x.com'+path,'access':'referenced_by_publisher_not_fetched'}
    if urllib.parse.unquote(path.rsplit('/',1)[-1]) in ('.','..'):return None
    if (host=='linkedin.com' or host.endswith('.linkedin.com')) and (re.fullmatch(r'/posts/[A-Za-z0-9_%.-]+',path) or re.fullmatch(r'/feed/update/urn:li:activity:[0-9]{8,25}',path)):
        return {'platform':'LinkedIn','url':'https://www.linkedin.com'+path,'access':'referenced_by_publisher_not_fetched'}
    return None

class ReferencedPosts(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.references=[]
    def handle_starttag(self,tag,attrs):
        if tag!='a' or len(self.references)>=6:return
        ref=social_reference(dict(attrs).get('href',''))
        if ref and ref not in self.references:self.references.append(ref)

def referenced_posts(content):
    p=ReferencedPosts();p.feed(content);return p.references

def publisher_group(source):
    if source.get('publisher_group'):return source['publisher_group']
    host=(urllib.parse.urlsplit(source['url']).hostname or '').removeprefix('www.')
    if host in ('bbc.com','bbc.co.uk','feeds.bbci.co.uk'):return 'bbc'
    if host.endswith('.lemonde.fr') or host=='lemonde.fr':return 'lemonde'
    return host

def corroboration_error(article,sources):
    cited=[sources[r] for r in article['source_ids']]
    for lead in cited:
        if lead.get('requires_corroboration') and not any(not s.get('requires_corroboration') and publisher_group(s)!=publisher_group(lead) for s in cited):
            return 'Newsletter/social claim needs separately retrieved evidence from another publisher; a post link or search snippet is not corroboration'
    return None

class PublicReferenceLinks(HTMLParser):
    def __init__(self,allowed):super().__init__(convert_charrefs=True);self.allowed=allowed;self.urls=[]
    def handle_starttag(self,tag,attrs):
        from backend.retrieval import safe_url
        if tag!='a' or len(self.urls)>=4:return
        url=dict(attrs).get('href','')
        if not safe_url(url,self.allowed):return
        p=urllib.parse.urlsplit(url);host=p.hostname
        if any(host==h or host.endswith('.'+h) for h in ('linkedin.com','x.com','twitter.com','substack.com')):return
        if any(k.lower() in ('token','access_token','auth','jwt','subscriber_id','email') for k,v in urllib.parse.parse_qsl(p.query)):return
        clean=urllib.parse.urlunsplit((p.scheme,p.netloc,p.path,p.query,''))
        if clean not in self.urls:self.urls.append(clean)

def public_reference_links(content,allowed):
    parser=PublicReferenceLinks(allowed);parser.feed(content);return parser.urls
