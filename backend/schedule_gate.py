"""Keep UTC scheduler ticks aligned with Paris winter/summer publication slots."""
import os
from datetime import datetime,timezone
from zoneinfo import ZoneInfo

PARIS=ZoneInfo('Europe/Paris')
def primary_due(now):
    if now.tzinfo is None:raise ValueError('Schedule clock must be timezone-aware')
    local=now.astimezone(PARIS);minute=local.hour*60+local.minute
    # Windows admit ordinary scheduler delays without running an early tick.
    return 420<=minute<510 or 540<=minute<1440

def watchdog_due(now):
    local=now.astimezone(PARIS);minute=local.hour*60+local.minute
    return 7<=local.hour<=23 and 10<=local.minute<30

def prepare_due(now):
    local=now.astimezone(PARIS);return local.hour==6

def main():
    now=datetime.now(timezone.utc);local=now.astimezone(PARIS)
    window=prepare_due(now) if os.environ.get('PREPARE_ONLY')=='true' else primary_due(now)
    if os.environ.get('SCHEDULE_CRON')=='55 4,5 * * *':window=local.hour==6 and local.minute>=55
    due=os.environ.get('GITHUB_EVENT_NAME')!='schedule' or window
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:output.write('due='+str(due).lower()+'\n')
    print('Paris publication window: '+('due' if due else 'outside daily slots; no generation'))
if __name__=='__main__':main()
