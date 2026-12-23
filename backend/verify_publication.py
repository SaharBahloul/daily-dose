"""Exercise production publication RPCs in a rolled-back database transaction; no AI calls."""
import argparse,json
from pathlib import Path
from backend.pipeline import Database,request

def main():
    p=argparse.ArgumentParser();p.add_argument('artifact');p.add_argument('--refresh',action='store_true');args=p.parse_args()
    result=json.loads(Path(args.artifact).read_text());edition=result['edition']
    if edition.get('automation',{}).get('status')!='validated':raise SystemExit('Not a validated live-test artifact')
    from backend.schema import validate_storage_text
    validate_storage_text(edition)
    db=Database()
    endpoint=db.url+'editions?select=edition_date,published_at&status=eq.published&order=edition_date.desc'
    before=request(endpoint,headers=db.headers)
    if not db.rpc('test_automation_transaction',{'p_payload':edition}):raise SystemExit('Publication transaction test failed')
    if args.refresh and not db.rpc('test_refresh_transaction',{'p_payload':edition}):raise SystemExit('Atomic refresh transaction test failed')
    after=request(endpoint,headers=db.headers)
    if before!=after:raise SystemExit('Public edition list changed during test; investigate')
    print('LIVE DATABASE SAVE/PUBLISH TEST PASSED: actual production RPCs succeeded; test transaction rolled back and published editions unchanged. No AI calls.')
if __name__=='__main__':main()
