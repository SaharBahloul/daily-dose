"""Deduplicated GitHub notifications, with no AI or public-edition writes."""
import os,re,time
from datetime import datetime,timezone
from backend.pipeline import request
from backend.schedule_gate import PARIS

PREFIX='Daily Dose publication delayed — '
MARKER='<!-- daily-dose-publication-alert-v1 -->'

def notify(now,repository,token,fresh,fetch=request,test=False):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repository):raise ValueError('Invalid repository')
    owner=repository.split('/')[0]
    local=now.astimezone(PARIS)
    title=PREFIX+local.date().isoformat()+(' [TEST]' if test else '')
    headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'}
    endpoint='https://api.github.com/repos/'+repository+'/issues'
    issues=fetch(endpoint+'?state=all&creator=github-actions%5Bbot%5D&per_page=100',headers=headers,timeout=20)
    own=[i for i in issues if i.get('user',{}).get('login')=='github-actions[bot]' and i.get('title')==title and MARKER in (i.get('body') or '') and 'pull_request' not in i]
    if fresh:
        for issue in own:
            if issue['state']!='open':continue
            number=str(int(issue['number']))
            fetch(endpoint+'/'+number+'/comments',data={'body':('@'+owner+' **TEST recovery notification:** no outage occurred; today’s edition was unchanged.' if test else '@'+owner+' **Recovered:** all five sections are now live for '+local.date().isoformat()+'. Automatic retries stopped generating content. Optional photos never block publication.')},headers=headers,method='POST',timeout=20)
            fetch(endpoint+'/'+number,data={'state':'closed','state_reason':'completed'},headers=headers,method='PATCH',timeout=20)
        return 'recovered' if any(i['state']=='open' for i in own) else 'healthy'
    if own:return 'already_notified'
    body=MARKER+'\n\n@'+owner+'\n\n'
    if test:body+='**TEST notification only. No outage occurred. Today’s edition is unchanged.**\n\n'
    else:body+='Today’s complete five-section edition is not confirmed live as of '+local.strftime('%H:%M Europe/Paris')+'. This can indicate a publication delay or an availability-check failure.\n\n'
    body+='Automatic recovery checks continue until midnight Paris; AI retries are bounded and use a cooldown. Source and AI checks remain required; missing photos never block publication. This issue is created once per day and closes with a recovery notice once the complete edition is confirmed live.\n\n[Live app](https://daily-dose-heh.pages.dev) · [Workflow logs](https://github.com/'+repository+'/actions)\n\nNo AI calls or paid notification services are used by this alert.'
    issue=fetch(endpoint,data={'title':title,'body':body},headers=headers,method='POST',timeout=20)
    return 'created'

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--test',action='store_true');args=p.parse_args()
    now=datetime.now(timezone.utc);repo=os.environ['GITHUB_REPOSITORY'];token=os.environ['GH_TOKEN']
    if args.test:
        print('TEST ALERT: '+notify(now,repo,token,False,test=True))
        # Issue listing is eventually consistent immediately after creation.
        for attempt in range(5):
            result=notify(now,repo,token,True,test=True)
            if result=='recovered':break
            time.sleep(2*(attempt+1))
        else:raise ValueError('Test alert recovery closure was not confirmed')
        print('TEST RECOVERY: '+result)
        for attempt in range(5):
            # Read-only verification avoids creating any second test issue.
            endpoint='https://api.github.com/repos/'+repo+'/issues?state=all&creator=github-actions%5Bbot%5D&per_page=100'
            issues=request(endpoint,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'},timeout=20)
            closed=[i for i in issues if i.get('title')==PREFIX+now.astimezone(PARIS).date().isoformat()+' [TEST]' and i.get('user',{}).get('login')=='github-actions[bot]' and i.get('state')=='closed']
            if closed:break
            time.sleep(2*(attempt+1))
        else:raise ValueError('Test alert closed state not visible')
        print('TEST ALERT PASSED: notification and recovery comment sent; issue closed; no AI calls or edition writes.')
    else:
        if now.astimezone(PARIS).hour<7:
            print('ALERT SKIP: before 07:00 Paris deadline; early preparation/publication recovery continues.');return
        from backend.freshness_watchdog import live_today
        print('PUBLICATION ALERT: '+notify(now,repo,token,live_today(now,request)))
if __name__=='__main__':main()
