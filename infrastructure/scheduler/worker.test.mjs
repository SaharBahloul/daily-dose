import {test} from 'node:test';
import assert from 'node:assert/strict';
import {tick,parisClock} from './worker.mjs';
const env={GITHUB_ACTIONS_TOKEN:'test-only'};
const response=(body,ok=true)=>({ok,status:ok?200:503,json:async()=>body});
test('Paris winter/summer and DST dates',()=>{
  assert.equal(parisClock(new Date('2026-12-25T05:23Z')).hour,6);
  assert.equal(parisClock(new Date('2026-07-01T04:23Z')).hour,6);
  assert.equal(parisClock(new Date('2026-03-29T04:23Z')).hour,6);
});
test('early timer never calls GitHub',async()=>{
  assert.match(await tick(env,new Date('2026-12-25T03:23Z'),()=>{throw Error('must not fetch');}),/before/);
});
test('missing or unavailable public edition dispatches only guarded watchdog',async()=>{
  for(const unavailable of [false,true]){
    const calls=[];
    const fetcher=async(url,args)=>{calls.push([url,args]);if(calls.length===1)return response({latest:{}},!unavailable);if(calls.length===2)return response({workflow_runs:[]});return response({});};
    assert.match(await tick(env,new Date('2026-12-25T08:53Z'),fetcher),/dispatched/);
    assert.equal(calls.length,3);assert.equal(calls[2][1].body,'{"ref":"main"}');
    assert.match(calls[2][0],/freshness-watchdog.yml\/dispatches$/);
  }
});
test('complete current edition stops without GitHub API calls',async()=>{
  const names=['World Today','Startup Radar','Emerging Trends','Career Intelligence','English Vocabulary','Two Facts of the Day'];
  const payload={sections:names.map((name,i)=>({name,items:Array([5,5,1,1,5,2][i]).fill({})}))};
  const latest={edition_date:'2026-12-25',published_at:'2026-12-25T05:40:00Z',path:'/data/editions/current.hash.json'};
  let calls=0;
  const fetcher=async(url,args)=>{
    assert.match(args.headers['User-Agent'],/^DailyDose\/1\.0/);assert.equal(args.headers.Authorization,undefined);
    return response(++calls===1?{latest}:{...latest,payload});
  };
  assert.match(await tick(env,new Date('2026-12-25T08:23Z'),fetcher),/healthy/);assert.equal(calls,2);
});
test('already active watchdog is not duplicated',async()=>{
  let calls=0;const now=new Date('2026-12-25T08:53Z');
  const fetcher=async()=>response(++calls===1?{latest:{}}:{workflow_runs:[{status:'queued',created_at:now.toISOString()}]});
  assert.match(await tick(env,now,fetcher),/already active/);assert.equal(calls,2);
});
test('no public HTTP trigger is exposed',async()=>{
  const worker=(await import('./worker.mjs')).default;assert.equal((await worker.fetch()).status,404);
});
test('live connection verification dispatches only the read-only workflow mode',async()=>{
  const {runScheduled}=await import('./worker.mjs');
  const now=new Date('2026-12-26T17:00:00Z');const calls=[];
  const fetcher=async(url,args)=>{calls.push([url,args]);return response(calls.length===1?{workflow_runs:[]}:{});};
  const result=await runScheduled({cron:'* * * * *'},{...env,FALLBACK_VERIFY_UNTIL:'2026-12-26T17:20:00Z'},now,fetcher);
  assert.match(result,/verification dispatched/);assert.equal(calls.length,2);
  assert.deepEqual(JSON.parse(calls[1][1].body),{ref:'main',inputs:{verify_only:'true'}});
  assert.ok(calls.every(([url])=>url.startsWith('https://api.github.com/')));
});
test('temporary verification expires automatically and never becomes minute-by-minute recovery',async()=>{
  const {runScheduled}=await import('./worker.mjs');
  for(const stamp of [undefined,'invalid','2026-12-26T16:59:00Z','2026-12-26T18:00:00Z']){
    const result=await runScheduled({cron:'* * * * *'},{...env,FALLBACK_VERIFY_UNTIL:stamp},new Date('2026-12-26T17:00Z'),()=>{throw Error('must not fetch');});
    assert.match(result,/expired/);
  }
});
