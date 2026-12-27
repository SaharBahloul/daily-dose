"""Recover only failed or expired generation reservations; never active work."""
from datetime import date,datetime,timedelta
import urllib.parse,uuid

# The entire Actions job times out after 20 minutes. Leave a safety margin
# before recovering a reservation left by a terminated runner.
LEASE_MINUTES=25

class RetryDeferred(Exception):pass

QUOTA_PAUSE_MINUTES=180

def attempt_spacing(now,base=28):
    """Minutes between AI attempts: quick before 09:00 Paris, then slower.

    Worst case for a day that never succeeds is about 15 runs of at most four
    requests. A complete edition stops every AI attempt for the day.
    """
    from backend.schedule_gate import local_clock
    hour=local_clock(now).hour
    return base if hour<9 else max(base,60) if hour<12 else max(base,180)

def quota_reached(row):return 'HTTP 429' in (row.get('error') or '')

def cooldown_minutes(row,minimum):
    """Hold longer after the provider reports an exhausted free quota."""
    return max(minimum,QUOTA_PAUSE_MINUTES) if minimum and quota_reached(row) else minimum

def recover_retry_slot(db,day,now,request,min_retry_minutes=0):
    date.fromisoformat(day)
    rows=request(db.url+'generation_logs?edition_date=eq.'+day+'&select=token,status,started_at,error',headers=db.headers)
    if not rows:return False
    row=rows[0];status=row['status'];token=str(uuid.UUID(row['token']))
    if status not in ('failed','running'):return False
    min_retry_minutes=cooldown_minutes(row,min_retry_minutes)
    if status=='failed' and min_retry_minutes:
        started=datetime.fromisoformat(row['started_at'].replace('Z','+00:00'))
        if started.tzinfo is None:raise RetryDeferred('Failed reservation has no timezone; refusing unsafe recovery')
        remaining=min_retry_minutes*60-(now-started).total_seconds()
        if remaining>0:raise RetryDeferred('AI retry cooldown: '+str(int(remaining)+1)+' seconds remaining; published/prepared content is still reused immediately')
    cutoff=now-timedelta(minutes=LEASE_MINUTES)
    if status=='running':
        started=datetime.fromisoformat(row['started_at'].replace('Z','+00:00'))
        if started.tzinfo is None or started>=cutoff:return False
    # Compare-and-delete protects a newer reservation if state changes between
    # SELECT and DELETE. No editions, drafts or revisions are deleted.
    filters='edition_date=eq.'+day+'&token=eq.'+token+'&status=eq.'+status
    if status=='running':filters+='&started_at=lt.'+urllib.parse.quote(cutoff.isoformat(),safe='')
    removed=request(db.url+'generation_logs?'+filters,headers={**db.headers,'Prefer':'return=representation'},method='DELETE')
    if removed:print('Retry recovered '+('failed' if status=='failed' else 'expired')+' generation reservation for '+day,flush=True)
    return bool(removed)
