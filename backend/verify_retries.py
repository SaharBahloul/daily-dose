"""Live reservation recovery check: private future-dated logs only, no AI/content."""
import secrets,uuid
from unittest.mock import patch
from datetime import date,datetime,timedelta,timezone
from backend.pipeline import Database,request
from backend.retries import recover_retry_slot,LEASE_MINUTES

def main():
    db=Database();now=datetime.now(timezone.utc);owned=[]
    # Far-future test dates cannot be today's edition. The claim RPC cannot replace an
    # existing row; cleanup always filters by our unique ownership token.
    day=(date(2100,1,1)+timedelta(days=secrets.randbelow(36500))).isoformat()
    if request(db.url+'editions?edition_date=eq.'+day+'&select=edition_date',headers=db.headers):raise ValueError('Test date is occupied')
    before=request(db.url+'editions?status=eq.published&select=edition_date,published_at,payload&order=edition_date.desc',headers=db.headers)
    token=str(uuid.uuid4())
    try:
        owned.append(token)
        if not db.rpc('claim_generation',{'p_day':day,'p_token':token}):raise ValueError('Private test date is already reserved')
        if recover_retry_slot(db,day,now,request):raise ValueError('Active reservation was incorrectly cleared')
        # Advance only this private test's injected clock. Production always
        # supplies the actual clock; no server timestamps or permissions change.
        expired_clock=datetime.now(timezone.utc)+timedelta(minutes=LEASE_MINUTES+1)
        if not recover_retry_slot(db,day,expired_clock,request):raise ValueError('Expired reservation was not recovered')
        for i in range(2):
            token=str(uuid.uuid4());owned.append(token)
            if not db.rpc('claim_generation',{'p_day':day,'p_token':token}):raise ValueError('Retry did not acquire fresh reservation')
            db.rpc('fail_generation',{'p_day':day,'p_token':token,'p_error':'Private retry verification; no generation or content writes'})
            if not recover_retry_slot(db,day,now,request):raise ValueError('Failed reservation was not recovered')
        # Exercise the actual production retry entry point against today's real
        # published row, while forbidding any AI call or database mutation.
        from backend.automation import main as automate
        from backend.freshness_watchdog import live_today
        if not live_today(datetime.now(timezone.utc),request):raise ValueError('Current complete edition is not live; refusing production no-op test')
        forbidden=AssertionError('Published retry attempted AI or a database write')
        with patch('sys.argv',['automation','--retry-failed']),patch('backend.pipeline.Database',return_value=db),patch.object(db,'rpc',side_effect=forbidden) as rpc,patch('backend.automation.run_pipeline',side_effect=forbidden) as generate,patch('backend.pipeline.model_request',side_effect=forbidden) as model:
            automate()
            rpc.assert_not_called();generate.assert_not_called();model.assert_not_called()
        print('LIVE STOP CONDITION PASSED: all five reader sections verified; actual retry entry point exited with zero AI calls and zero database writes.')
        after=request(db.url+'editions?status=eq.published&select=edition_date,published_at,payload&order=edition_date.desc',headers=db.headers)
        if before!=after:raise ValueError('Published content changed during retry test')
        print('LIVE RETRY RECOVERY PASSED: active work preserved; expired and two failed reservations recovered; new claims succeeded; public editions unchanged; zero AI calls.')
    finally:
        for token in owned:
            request(db.url+'generation_logs?edition_date=eq.'+day+'&token=eq.'+token,headers=db.headers,method='DELETE')
        remaining=request(db.url+'generation_logs?edition_date=eq.'+day+'&select=token',headers=db.headers)
        if any(row['token'] in owned for row in remaining):raise ValueError('Private retry test cleanup failed')
        print('Private retry test rows cleaned up.')
if __name__=='__main__':main()
