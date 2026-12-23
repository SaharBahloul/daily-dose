"""Defensive HTTP destination checks; standard TLS verification remains enabled."""
import ipaddress
import socket
import urllib.parse
import urllib.request

def public_url(url):
    try:
        p=urllib.parse.urlsplit(url)
        if len(url)>4096 or any(ord(c)<32 for c in url):return False
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):return False
        host=p.hostname.lower().rstrip('.')
        if host=='localhost' or host.endswith(('.localhost','.local','.internal')) or '.' not in host:return False
        try:return ipaddress.ip_address(host).is_global
        except ValueError:return True
    except (ValueError,TypeError):return False

def check_destination(url):
    if not public_url(url):raise ValueError('Blocked non-public HTTPS destination')
    p=urllib.parse.urlsplit(url)
    addresses=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):raise ValueError('Blocked private or reserved DNS destination')

class SafeRedirects(urllib.request.HTTPRedirectHandler):
    max_redirections=3
    max_repeats=2
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        check_destination(newurl)
        if req.get_method() not in ('GET','HEAD') or any(k.lower() in ('authorization','apikey','x-goog-api-key') for k in req.headers):raise ValueError('Credentialed/API requests must not redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)
