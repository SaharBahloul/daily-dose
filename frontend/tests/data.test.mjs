import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readingMinutes,parisDay,loadEdition,loadIndex,safeExternalUrl,loadCorrections} from '../.test-build/data.js';
const article={id:'test',headline:'Headline',category:'News',summary:'word '.repeat(199),context:'Context',why_it_matters:'Significance',event_date:null,source_ids:[]};
test('reading time includes context and significance, not just the summary',()=>{assert.equal(readingMinutes([{items:[article]}]),2)});
test('vocabulary time counts displayed example and usage, not hidden significance',()=>{assert.equal(readingMinutes([{items:[{...article,summary:'Definition',term:'Term',why_it_matters:'hidden '.repeat(1000),example:'Example',usage_context:'Usage'}]}]),1)});
test('Paris dates follow winter and summer midnight, independently of browser locale',()=>{assert.equal(parisDay(new Date('2026-12-22T23:30:00Z')),'2026-12-23');assert.equal(parisDay(new Date('2026-06-22T22:30:00Z')),'2026-06-23')});
test('external and traversal snapshot paths cannot cause requests',async()=>{
 let calls=0;globalThis.fetch=async()=>{calls++;throw Error('must not fetch')};
 for(const path of ['https://attacker.example/data.json','/data/../secret.json','/data/%2e%2e/secret.json'])await assert.rejects(loadEdition({edition_date:'2026-12-23',published_at:'2026-12-23T07:00:00Z',path}));
 assert.equal(calls,0);
});
test('an HTML SPA fallback is not treated as valid edition JSON',async()=>{
 globalThis.fetch=async()=>new Response('<html>app</html>',{headers:{'Content-Type':'text/html'}});
 await assert.rejects(loadIndex());
});

const storage=new Map();Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v)}});
const valid=()=>({edition_date:'2026-12-23',published_at:'2026-12-23T07:00:00Z',payload:{sections:[{name:'World Today',items:[{...article,source_ids:['s']}]}],sources:[{id:'s',publisher:'Source',url:'https://example.org/story',published_at:'2026-12-23T06:00:00Z'}]}});
const entry={edition_date:'2026-12-23',published_at:'2026-12-23T07:00:00Z',path:'/data/editions/test.json'};
test('malformed sections and unresolved citations cannot crash the reader',async()=>{
 for(const mutate of [r=>r.payload.sections[0].items=null,r=>r.payload.sections[0].items[0].source_ids=['missing'],r=>r.payload.sources[0].url='javascript:alert(1)',r=>r.payload.sections[0].items[0].image={url:'https://example.org/image.jpg'}]){
  storage.clear();const row=valid();mutate(row);globalThis.fetch=async()=>Response.json(row);await assert.rejects(loadEdition(entry));
 }
});
test('a valid offline edition survives a later malformed response',async()=>{
 storage.clear();globalThis.fetch=async()=>Response.json(valid());const row=await loadEdition(entry);
 globalThis.fetch=async()=>Response.json({payload:{sections:null}});assert.deepEqual(await loadEdition(entry),row);storage.clear();
});
test('source URLs reject executable schemes, credentials and control characters',()=>{
 for(const value of ['javascript:alert(1)','data:text/html,test','https://user:pass@example.org','https://example.org/\nsecret',null])assert.equal(safeExternalUrl(value),false);
 assert.equal(safeExternalUrl('https://example.org/story'),true);
});
test('malformed archive entries and unsafe corrections are rejected',async()=>{
 storage.clear();globalThis.fetch=async()=>Response.json({version:1,latest:entry,editions:[{edition_date:{bad:true}}],vocabulary:[],corrections:'/data/corrections.json'});await assert.rejects(loadIndex());
 globalThis.fetch=async()=>Response.json([{edition_date:'2026-12-23',created_at:'2026-12-23T07:00:00Z',explanation:'Correction',source_url:'javascript:alert(1)'}]);await assert.rejects(loadCorrections({corrections:'/data/corrections.json'}));
});

test('public post references retain platform boundaries and cannot claim independent verification',async()=>{
 for(const ref of [{platform:'X',url:'https://attacker.example/post',access:'referenced_by_publisher_not_fetched'},{platform:'X',url:'https://x.com/Example/status/1234567890123456789',access:'verified'}]){
  storage.clear();const row=valid();row.payload.sources[0].platform_references=[ref];globalThis.fetch=async()=>Response.json(row);await assert.rejects(loadEdition(entry));
 }
 storage.clear();const row=valid();row.payload.sources[0].platform_references=[{platform:'LinkedIn',url:'https://www.linkedin.com/posts/example-public-1234567890123456789',access:'referenced_by_publisher_not_fetched'}];globalThis.fetch=async()=>Response.json(row);assert.equal((await loadEdition(entry)).payload.sources[0].platform_references[0].platform,'LinkedIn');storage.clear();
});
