"""Paris start times, never narrow windows: delayed ticks remain useful all day."""
import os
from datetime import datetime,timezone
from zoneinfo import ZoneInfo

PARIS=ZoneInfo('Europe/Paris')

def local_clock(now):
    if now.tzinfo is None:raise ValueError('Schedule clock must be timezone-aware')
    return now.astimezone(PARIS)

def primary_due(now):return local_clock(now).hour>=6

def watchdog_due(now):return local_clock(now).hour>=6

def prepare_due(now):return local_clock(now).hour>=5

def main():
    now=datetime.now(timezone.utc);local=local_clock(now)
    prepare=os.environ.get('PREPARE_ONLY')=='true'
    scheduled=os.environ.get('GITHUB_EVENT_NAME')=='schedule'
    window=prepare_due(now) if prepare else primary_due(now)
    due=not scheduled or window
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:output.write('due='+str(due).lower()+'\n')
    reason='manual dispatch' if not scheduled else ('current Paris date is eligible; delayed ticks accepted' if due else 'before '+('05:00 preparation' if prepare else '06:00 publication')+' Paris start; next timer tick will retry')
    print('SCHEDULE '+('RUN' if due else 'SKIP')+': '+reason+'; Paris clock='+local.isoformat()+'; cron='+os.environ.get('SCHEDULE_CRON','not supplied'))
if __name__=='__main__':main()
