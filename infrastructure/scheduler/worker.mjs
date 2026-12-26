// Optional independent timer. No AI, DB access, UI routes, or paid bindings.
const SITE = 'https://daily-dose-heh.pages.dev';
const REPO = 'SaharBahloul/daily-dose';
const PUBLIC_HEADERS = {'User-Agent':'DailyDose/1.0 (+https://github.com/SaharBahloul/daily-dose; fallback scheduler)','Accept':'application/json'};
export function parisClock(now) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
    timeZone:'Europe/Paris', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', hourCycle:'h23',
  }).formatToParts(now).map(p=>[p.type,p.value]));
  return {day:`${parts.year}-${parts.month}-${parts.day}`,hour:Number(parts.hour)};
}
function complete(payload) {
  const sections=new Map((payload?.sections||[]).map(s=>[s.name,s.items?.length||0]));
  return sections.get('World Today')>=5 && sections.get('Startup Radar')>=4 &&
    sections.get('Emerging Trends')>=1 && sections.get('Career Intelligence')>=1 &&
    sections.get('English Vocabulary')>=5 && sections.get('Two Facts of the Day')===2;
}
export async function tick(env,now=new Date(),fetcher=fetch) {
  const {day,hour}=parisClock(now);
  if(hour<6)return 'skip: before 06:00 Paris';
  // Public failures are treated as stale, never as proof of publication.
  try {
    const indexResponse=await fetcher(`${SITE}/data/index.json?fallback=${day}`,{headers:{...PUBLIC_HEADERS,'Cache-Control':'no-cache'},signal:AbortSignal.timeout(15000)});
    if(!indexResponse.ok)throw Error('index unavailable');
    const index=await indexResponse.json();const latest=index.latest;
    if(latest?.edition_date===day && /^\/data\/editions\/[a-zA-Z0-9._-]+\.json$/.test(latest.path)) {
      const response=await fetcher(SITE+latest.path,{headers:PUBLIC_HEADERS,signal:AbortSignal.timeout(15000)});
      if(!response.ok)throw Error('edition unavailable');
      const row=await response.json();const stamp=new Date(row.published_at);
      if(row.edition_date===day && row.published_at===latest.published_at && !isNaN(stamp) && stamp<=now && parisClock(stamp).day===day && complete(row.payload))return 'healthy: no dispatch or AI';
    }
  } catch { /* Continue to guarded GitHub recovery. Never print provider bodies. */ }
  return dispatchWatchdog(env,now,fetcher,false);
}

export async function dispatchWatchdog(env,now=new Date(),fetcher=fetch,verifyOnly=false) {
  if(!env.GITHUB_ACTIONS_TOKEN)throw Error('Missing private GitHub Actions token');
  const headers={'Authorization':`Bearer ${env.GITHUB_ACTIONS_TOKEN}`,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'DailyDose-independent-scheduler'};
  const root=`https://api.github.com/repos/${REPO}/actions/workflows/freshness-watchdog.yml`;
  const running=await fetcher(root+'/runs?branch=main&per_page=20',{headers,signal:AbortSignal.timeout(15000)});
  if(!running.ok)throw Error('Cannot inspect watchdog runs; HTTP '+running.status);
  const runs=await running.json();
  if((runs.workflow_runs||[]).some(r=>['queued','in_progress','waiting','pending','requested'].includes(r.status) && now-new Date(r.run_started_at||r.created_at)<1800000))return 'skip: watchdog already active';
  const response=await fetcher(root+'/dispatches',{method:'POST',headers:{...headers,'Content-Type':'application/json'},body:JSON.stringify(verifyOnly?{ref:'main',inputs:{verify_only:'true'}}:{ref:'main'}),signal:AbortSignal.timeout(15000)});
  if(!response.ok)throw Error('Watchdog dispatch failed; HTTP '+response.status);
  return verifyOnly?'verification dispatched: read-only GitHub workflow; zero AI or edition writes':'dispatched: guarded watchdog handles DB reuse, retries and alerts';
}

export function verificationActive(env,now) {
  const until=Date.parse(env.FALLBACK_VERIFY_UNTIL||'');
  return Number.isFinite(until) && until>now.getTime() && until-now.getTime()<=30*60*1000;
}
export async function runScheduled(event,env,now=new Date(),fetcher=fetch) {
  const verify=verificationActive(env,now);
  if(event.cron==='* * * * *' && !verify)return 'verification expired: temporary test tick skipped';
  return verify?dispatchWatchdog(env,now,fetcher,true):tick(env,now,fetcher);
}

export default {
  async scheduled(_event,env,ctx) {ctx.waitUntil(runScheduled(_event,env).then(result=>console.log(result)));},
  async fetch() {return new Response('Not found',{status:404});},
};
