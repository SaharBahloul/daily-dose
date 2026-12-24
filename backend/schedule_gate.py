"""Keep UTC scheduler ticks aligned with Paris winter/summer publication slots."""
import os
from datetime import datetime,timezone
from zoneinfo import ZoneInfo

PARIS=ZoneInfo('Europe/Paris')
def primary_due(now):
    if now.tzinfo is None:raise ValueError('Schedule clock must be timezone-aware')
    local=now.astimezone(PARIS);minute=local.hour*60+local.minute
    # Windows admit ordinary scheduler delays without running an early tick.
    return 420<=minute<510 or 540<=minute<570

def watchdog_due(now):
    local=now.astimezone(PARIS);minute=local.hour*60+local.minute
    return 430<=minute<450 or 550<=minute<580

def main():
    due=os.environ.get('GITHUB_EVENT_NAME')!='schedule' or primary_due(datetime.now(timezone.utc))
    with open(os.environ['GITHUB_OUTPUT'],'a') as output:output.write('due='+str(due).lower()+'\n')
    print('Paris publication window: '+('due' if due else 'outside morning slots; no generation'))
if __name__=='__main__':main()
