"""Check public delivery independently and dispatch a guarded recovery if stale."""
import json,os,re
from datetime import datetime,timezone
from pathlib import Path
from backend.pipeline import request
from backend.schedule_gate import PARIS,watchdog_due
from backend.verify_delivery import SITE,PUBLIC_HEADERS

def live_row(now,fetch):
    """Return the readable current-day public edition, or None."""
    today=now.astimezone(PARIS).date().isoformat()
    try:
        index=fetch(SITE+'/data/index.json?freshness='+today,headers={**PUBLIC_HEADERS,'Cache-Control':'no-cache'},timeout=20)
        latest=index.get('latest',{})
        if latest.get('edition_date')!=today or not re.fullmatch(r'/data/editions/[a-zA-Z0-9._-]+\.json',latest.get('path','')):return None
        row=fetch(SITE+latest['path'],headers=PUBLIC_HEADERS,timeout=20)
        if row.get('edition_date')!=today or row.get('published_at')!=latest.get('published_at'):return None
        from backend.publication_state import current_publication
        if not current_publication(row,now):return None
        payload=row['payload']
        from backend.photos import validate_required
        config=json.loads((Path(__file__).parent/'config.json').read_text())
        if config.get('require_all_story_photos',False):validate_required(payload)
        return row
    except Exception as exc:
        print('PUBLIC CHECK FAILED: '+type(exc).__name__+'; will recover or alert without exposing response bodies.');return None

def live_today(now,fetch):return live_row(now,fetch) is not None

def published_today(now,fetch=request):
    """Use the public read-only API to distinguish delivery loss from missing text."""
    base=os.environ.get('SUPABASE_URL','').rstrip('/')
    key=os.environ.get('SUPABASE_PUBLIC_KEY')
    if not base or not key:
        print('RECOVERY: public database lookup unconfigured; normal pipeline will check existing editions before AI.');return None
    today=now.astimezone(PARIS).date().isoformat()
    rows=fetch(base+'/rest/v1/editions?edition_date=eq.'+today+'&status=eq.published&select=edition_date,published_at',headers={'apikey':key},timeout=20)
    return bool(rows)

def recent_active(run,now):
    if run.get('status') not in ('queued','in_progress','waiting','pending','requested'):return False
    try:
        stamp=datetime.fromisoformat((run.get('run_started_at') or run['created_at']).replace('Z','+00:00'))
        if (now-stamp).total_seconds()>1800:
            print('RECOVERY: stale workflow run '+str(run.get('id','unknown'))+' exceeds the 20-minute job limit plus margin; it will not block a new request.');return False
    except (KeyError,ValueError,TypeError):pass
    return True

def recover(now,repository,token,fetch=request):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repository):raise ValueError('Invalid repository')
    from backend.publication_state import needs_topup
    row=live_row(now,fetch);topup=row is not None and needs_topup(row,now)
    if row is not None and not topup:
        print('RECOVERY SKIP: current-day edition is live; zero generation or deployment requests.');return 'fresh'
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'}
    endpoint='https://api.github.com/repos/'+repository+'/actions/workflows/daily-edition.yml'
    runs=fetch(endpoint+'/runs?branch=main&per_page=100',headers=headers,timeout=20)
    if any(recent_active(r,now) for r in runs.get('workflow_runs',[])):
        print('RECOVERY SKIP: a recent daily publication/recovery is active; a later watchdog tick checks again.');return 'already_running'
    if topup:
        fetch(endpoint+'/dispatches',data={'ref':'main','inputs':{'retry_failed':'true'}},headers=headers,method='POST',timeout=20)
        print('TOP-UP DISPATCH: partial edition stays live while verified additions are searched.');return 'topup_dispatched'
    try:exists=published_today(now,fetch)
    except Exception as exc:
        print('DATABASE CHECK FAILED: '+type(exc).__name__+'; dispatching guarded idempotent recovery.');exists=None
    inputs={'export_only':'true'} if exists else {'retry_failed':'true'}
    fetch(endpoint+'/dispatches',data={'ref':'main','inputs':inputs},headers=headers,method='POST',timeout=20)
    print('RECOVERY DISPATCH: '+('export/deploy only; published database edition reused with zero AI calls' if exists else 'normal pipeline; published/prepared content is checked before any AI call'))
    return 'export_dispatched' if exists else 'recovery_dispatched'

def main():
    now=datetime.now(timezone.utc)
    if os.environ.get('GITHUB_EVENT_NAME')=='schedule' and not watchdog_due(now):
        print('UTC watchdog: before 06:00 Paris start; later ticks will check the current Paris date.');return
    result=recover(now,os.environ['GITHUB_REPOSITORY'],os.environ['GH_TOKEN'])
    Path('artifacts').mkdir(exist_ok=True)
    Path('artifacts/watchdog-result.json').write_text(json.dumps({'checked_at':now.isoformat(),'result':result,'generation_workflow':'daily-edition.yml'},indent=2))
    print('UTC freshness watchdog: '+result+'. Existing generation, audit, photo and publication gates remain in force.')
if __name__=='__main__':main()
