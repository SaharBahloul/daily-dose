"""Check public delivery independently and dispatch a guarded recovery if stale."""
import json,os,re
from datetime import datetime,timezone
from pathlib import Path
from backend.pipeline import request
from backend.schedule_gate import PARIS,watchdog_due
from backend.verify_delivery import SITE,PUBLIC_HEADERS

def live_today(now,fetch):
    today=now.astimezone(PARIS).date().isoformat()
    try:
        index=fetch(SITE+'/data/index.json?freshness='+today,headers={**PUBLIC_HEADERS,'Cache-Control':'no-cache'},timeout=20)
        latest=index.get('latest',{})
        if latest.get('edition_date')!=today or not re.fullmatch(r'/data/editions/[a-zA-Z0-9._-]+\.json',latest.get('path','')):return False
        row=fetch(SITE+latest['path'],headers=PUBLIC_HEADERS,timeout=20)
        if row.get('edition_date')!=today or row.get('published_at')!=latest.get('published_at'):return False
        stamp=datetime.fromisoformat(row['published_at'])
        if stamp.tzinfo is None or stamp>now or stamp.astimezone(PARIS).date().isoformat()!=today:return False
        from backend.photos import validate_required
        from backend.automation import normalize_sections
        payload=normalize_sections(row['payload'])
        counts=[len(s['items']) for s in payload['sections']]
        if counts[0]<5 or counts[1]<4 or counts[2]<1 or counts[3]<1 or counts[5]<5 or counts[6]!=2:return False
        config=json.loads((Path(__file__).parent/'config.json').read_text())
        if config.get('require_all_story_photos',False):validate_required(payload)
        return True
    except Exception:return False

def recover(now,repository,token,fetch=request):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repository):raise ValueError('Invalid repository')
    if live_today(now,fetch):return 'fresh'
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'}
    endpoint='https://api.github.com/repos/'+repository+'/actions/workflows/daily-edition.yml'
    runs=fetch(endpoint+'/runs?branch=main&per_page=10',headers=headers,timeout=20)
    if any(r.get('status') in ('queued','in_progress','waiting','pending','requested') for r in runs.get('workflow_runs',[])):return 'already_running'
    fetch(endpoint+'/dispatches',data={'ref':'main','inputs':{'retry_failed':'true'}},headers=headers,method='POST',timeout=20)
    return 'recovery_dispatched'

def main():
    now=datetime.now(timezone.utc)
    if os.environ.get('GITHUB_EVENT_NAME')=='schedule' and not watchdog_due(now):
        print('UTC watchdog: outside Paris freshness-check windows; no requests or AI calls.');return
    result=recover(now,os.environ['GITHUB_REPOSITORY'],os.environ['GH_TOKEN'])
    Path('artifacts').mkdir(exist_ok=True)
    Path('artifacts/watchdog-result.json').write_text(json.dumps({'checked_at':now.isoformat(),'result':result,'generation_workflow':'daily-edition.yml'},indent=2))
    print('UTC freshness watchdog: '+result+'. Existing generation, audit, photo and publication gates remain in force.')
if __name__=='__main__':main()
