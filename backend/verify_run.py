"""Only trusted successful default-branch generation runs may supply publication artifacts."""
import os,re
from backend.pipeline import request

def validate_run(run,repository):
    if run.get('head_repository',{}).get('full_name')!=repository or run.get('head_branch')!='main' or run.get('status')!='completed' or run.get('conclusion')!='success' or run.get('path')!='.github/workflows/daily-edition.yml' or run.get('event') not in ('workflow_dispatch','schedule','push'):raise ValueError('Artifact must come from a successful trusted main-branch Daily edition run')

def main():
    run_id=os.environ.get('VERIFY_TEST_RUN') or os.environ.get('PUBLISH_TEST_RUN');repo=os.environ['GITHUB_REPOSITORY']
    if not run_id.isdigit() or not re.fullmatch(r'[\w.-]+/[\w.-]+',repo):raise ValueError('Invalid run or repository identifier')
    run=request('https://api.github.com/repos/'+repo+'/actions/runs/'+run_id,headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'})
    validate_run(run,repo);print('Trusted artifact origin verified')
if __name__=='__main__':main()
