"""Recover only failed or expired generation reservations; never active work."""
from datetime import date,datetime,timedelta
import urllib.parse,uuid

# The entire Actions job times out after 20 minutes. Leave a safety margin
# before recovering a reservation left by a terminated runner.
LEASE_MINUTES=25

class RetryDeferred(Exception):pass

def recover_retry_slot(db,day,now,request,min_retry_minutes=0):
    date.fromisoformat(day)
    rows=request(db.url+'generation_logs?edition_date=eq.'+day+'&select=token,status,started_at',headers=db.headers)
    if not rows:return False
    row=rows[0];status=row['status'];token=str(uuid.UUID(row['token']))
    if status not in ('failed','running'):return False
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
