import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readingMinutes,parisDay,loadEdition,loadIndex} from '../.test-build/data.js';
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
