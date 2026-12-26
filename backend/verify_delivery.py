"""Verify actual public delivery; distinguish a database save from a live edition."""
import argparse,json,os,re,subprocess,time,urllib.parse
from pathlib import Path
from backend.pipeline import request

SITE='https://daily-dose-heh.pages.dev'
PUBLIC_HEADERS={'User-Agent':'DailyDose/1.0 (+https://github.com/SaharBahloul/daily-dose; public delivery verification)','Accept':'application/json'}

def delivered(expected,fetch=request,content=None):
    try:
        index=fetch(SITE+'/data/index.json?delivery='+urllib.parse.quote(expected['published_at'],safe=''),headers={**PUBLIC_HEADERS,'Cache-Control':'no-cache'},timeout=15)
        latest=index.get('latest',{})
        if any(latest.get(k)!=expected[k] for k in ('path','edition_date','published_at')):return False
        if not re.fullmatch(r'/data/editions/[a-zA-Z0-9._-]+\.json',latest['path']):return False
        edition=fetch(SITE+latest['path'],headers=PUBLIC_HEADERS,timeout=15)
        return edition.get('edition_date')==expected['edition_date'] and edition.get('published_at')==expected['published_at'] and isinstance(edition.get('payload',{}).get('sections'),list) and (content is None or edition==content)
    except Exception:return False

def redeploy_needed(expected,checks,fetch=request,content=None):
    if delivered(expected,fetch,content):return False
    pages=[c for c in checks if c.get('name')=='Cloudflare Pages']
    # Do not cancel or duplicate a deployment that is already being built.
    from datetime import datetime,timezone
    for check in pages:
        if check.get('status') not in ('queued','in_progress','pending'):continue
        stamp=check.get('started_at') or check.get('created_at')
        try:stale=stamp and (datetime.now(timezone.utc)-datetime.fromisoformat(stamp.replace('Z','+00:00'))).total_seconds()>1200
        except (ValueError,TypeError):stale=False
        if not stale:
            print('DEPLOY SKIP: Cloudflare Pages build still active; later recovery will recheck.');return False
        print('DEPLOY: Pages build has exceeded 20 minutes; bounded redeployment is allowed.')
    return True

def deploy_retry_budget(commits,now,limit=3):
    """Cap empty deployment-retry commits; ordinary first publication is separate."""
    from datetime import datetime
    from backend.schedule_gate import PARIS
    today=now.astimezone(PARIS).date()
    if len(commits)>=100:
        print('DEPLOY RETRY SKIP: commit history page is saturated; refusing an incomplete budget count.');return False
    count=0
    for row in commits:
        commit=row.get('commit',{})
        if not commit.get('message','').startswith('Retry Daily Dose public delivery without regenerating content'):continue
        try:
            stamp=datetime.fromisoformat(commit['committer']['date'].replace('Z','+00:00'))
            if stamp.astimezone(PARIS).date()==today:count+=1
        except (KeyError,ValueError,TypeError):continue
    print('DEPLOY RETRY BUDGET: '+str(count)+'/'+str(limit)+' empty recovery commits used for this Paris date.')
    return count<limit

def main():
    p=argparse.ArgumentParser();p.add_argument('--redeploy-needed',action='store_true');p.add_argument('--require-today',action='store_true');p.add_argument('--timeout-seconds',type=int,default=240);args=p.parse_args()
    expected=json.loads(Path('frontend/public/data/index.json').read_text())['latest']
    if not re.fullmatch(r'/data/editions/[a-zA-Z0-9._-]+\.json',expected['path']):raise ValueError('Invalid local edition path')
    content=json.loads((Path('frontend/public')/expected['path'].lstrip('/')).read_text())
    if args.require_today:
        from datetime import datetime,timezone
        from backend.publication_state import current_publication
        if not current_publication(content,datetime.now(timezone.utc)):
            raise SystemExit('DELIVERY FAILED: local export is not a complete current Paris-day edition; yesterday cannot count as success')
    if args.redeploy_needed:
        repo=os.environ['GITHUB_REPOSITORY'];sha=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',repo) or not re.fullmatch('[a-f0-9]{40}',sha):raise ValueError('Invalid repository revision')
        checks=request('https://api.github.com/repos/'+repo+'/commits/'+sha+'/check-runs',headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'},timeout=20)
        if redeploy_needed(expected,checks.get('check_runs',[]),content=content):
            from datetime import datetime,timezone
            from backend.schedule_gate import PARIS
            now=datetime.now(timezone.utc)
            since=now.astimezone(PARIS).replace(hour=0,minute=0,second=0,microsecond=0).isoformat()
            commits=request('https://api.github.com/repos/'+repo+'/commits?sha=main&per_page=100&since='+urllib.parse.quote(since,safe=''),headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'},timeout=20)
            if not deploy_retry_budget(commits,now):raise SystemExit('DEPLOY RETRY SKIP: daily free-plan deployment retry limit reached; freshness alert remains active')
            print('Public edition is not delivered and no Pages build is running; one deployment retry is needed.')
            return
        raise SystemExit(1)
    deadline=time.monotonic()+min(max(args.timeout_seconds,0),240)
    while True:
        if delivered(expected,content=content):
            print('LIVE DELIVERY PASSED: production index and immutable edition match '+expected['edition_date']+' published '+expected['published_at']);return
        if time.monotonic()>=deadline:raise SystemExit('Production delivery not confirmed; scheduled recovery will check again. Existing public files retained.')
        time.sleep(10)
if __name__=='__main__':main()
