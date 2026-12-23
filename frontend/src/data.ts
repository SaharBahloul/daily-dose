export type Article={id:string;headline:string;category:string;summary:string;context?:string;why_it_matters:string;event_date:string|null;source_ids:string[];image?:{url:string;alt:string;credit:string;source_url:string;license:string;caption?:string;license_url?:string};term?:string;translation?:string;example?:string;usage_context?:string;synonyms?:string;common_mistake?:string};
export type PlatformReference={platform:'LinkedIn'|'X';url:string;access:'referenced_by_publisher_not_fetched'};
export type Source={id:string;publisher:string;url:string;published_at:string;author?:string;license?:string;license_url?:string;title?:string;source_type?:string;source_scope?:string;platform_references?:PlatformReference[]};
export type Edition={edition_date:string;published_at:string;payload:{sections:{name:string;updated_at?:string;items:Article[]}[];sources:Source[]}};
export type Correction={edition_date:string;explanation:string;source_url:string;created_at:string};
export type Entry={edition_date:string;published_at:string;path:string};
export type Index={version:number;latest:Entry;editions:Entry[];vocabulary:{year:string;path:string}[];corrections:string};

const safePath=(path:string)=>/^\/data\/[a-zA-Z0-9._/-]+\.json$/.test(path)&&!path.includes('..');
async function get<T>(path:string,signal?:AbortSignal):Promise<T>{
 if(!safePath(path))throw Error('Invalid public data path');
 const response=await fetch(path,{signal,credentials:'omit',headers:{Accept:'application/json'}});
 if(!response.ok||!response.headers.get('content-type')?.includes('application/json'))throw Error('Public edition unavailable');
 const text=await response.text();if(text.length>20_000_000)throw Error('Public snapshot too large');
 return JSON.parse(text) as T;
}
function save(key:string,value:unknown){try{localStorage.setItem(key,JSON.stringify(value));}catch{/* Storage is optional; the reader still works. */}}
function restore<T>(key:string):T|undefined{try{const raw=localStorage.getItem(key);return raw?JSON.parse(raw):undefined;}catch{return undefined;}}
export function safeExternalUrl(value:unknown):value is string{
 if(typeof value!=='string'||value.length>4096||/[\u0000-\u001f]/.test(value))return false;
 try{const url=new URL(value);return url.protocol==='https:'&&!url.username&&!url.password&&(!url.port||url.port==='443')}catch{return false}
}
function validateEdition(value:Edition){
 if(!value||!/^\d{4}-\d{2}-\d{2}$/.test(value.edition_date)||!Number.isFinite(Date.parse(value.published_at))||!Array.isArray(value.payload?.sections)||!Array.isArray(value.payload?.sources))throw Error('Invalid edition snapshot');
 const {sections,sources}=value.payload;
 const names=new Set(['World Today','Startup Radar','Emerging Trends','Career Intelligence','Real Earnings','English Vocabulary','Two Facts of the Day']);
 if(!sections.length||sections.length>7||sources.length>200)throw Error('Invalid edition size');
 const sourceIds=new Set<string>();const articleIds=new Set<string>();const sectionNames=new Set<string>();
 for(const source of sources){
  if(!source||typeof source.id!=='string'||sourceIds.has(source.id)||typeof source.publisher!=='string'||!safeExternalUrl(source.url)||(source.license_url&&!safeExternalUrl(source.license_url)))throw Error('Invalid source');
  if(source.platform_references!==undefined){
   if(!Array.isArray(source.platform_references)||source.platform_references.length>6||source.platform_references.some(ref=>{
    if(!ref||!safeExternalUrl(ref.url)||ref.access!=='referenced_by_publisher_not_fetched')return true;
    const url=new URL(ref.url);
    return ref.platform==='X'?url.hostname!=='x.com'||!/^\/(?:[A-Za-z0-9_]{1,15}\/status|i\/web\/status)\/[0-9]{8,25}$/.test(url.pathname):ref.platform==='LinkedIn'?url.hostname!=='www.linkedin.com'||!(/^\/posts\/[A-Za-z0-9_%.-]+$/.test(url.pathname)||/^\/feed\/update\/urn:li:activity:[0-9]{8,25}$/.test(url.pathname)):true;
   }))throw Error('Invalid public post reference');
  }
  sourceIds.add(source.id);
 }
 for(const section of sections){
  if(!section||!names.has(section.name)||sectionNames.has(section.name)||!Array.isArray(section.items)||section.items.length>100)throw Error('Invalid section');
  sectionNames.add(section.name);
  for(const article of section.items){
   if(!article||typeof article.id!=='string'||!/^[-a-zA-Z0-9_]{1,80}$/.test(article.id)||articleIds.has(article.id)||typeof article.headline!=='string'||typeof article.summary!=='string'||typeof article.category!=='string'||!Array.isArray(article.source_ids)||!article.source_ids.length||article.source_ids.some(id=>!sourceIds.has(id)))throw Error('Invalid sourced article');
   for(const key of ['context','why_it_matters','translation','example','usage_context','synonyms','common_mistake','term'] as const)if(article[key]!==undefined&&typeof article[key]!=='string')throw Error('Invalid article text');
   if(article.image&&(!safeExternalUrl(article.image.url)||!safeExternalUrl(article.image.source_url)||(article.image.license_url&&!safeExternalUrl(article.image.license_url))||!article.image.credit||!article.image.license))throw Error('Invalid image attribution');
   articleIds.add(article.id);
  }
 }
 return value;
}
function validateIndex(index:Index):Index{
 const entry=(e:Entry)=>e&&/^\d{4}-\d{2}-\d{2}$/.test(e.edition_date)&&Number.isFinite(Date.parse(e.published_at))&&safePath(e.path);
 if(!index||index.version!==1||!Array.isArray(index.editions)||!index.editions.length||index.editions.length>20000||!index.editions.every(entry)||!entry(index.latest)||!Array.isArray(index.vocabulary)||index.vocabulary.length>200||index.vocabulary.some(v=>!v||!/^\d{4}$/.test(v.year)||!safePath(v.path))||!safePath(index.corrections))throw Error('Invalid archive index');
 return index;
}
export async function loadIndex(signal?:AbortSignal):Promise<Index>{
 try{
  const index=await get<Index>('/data/index.json',signal);
  validateIndex(index);
  save('daily-dose-index',index);return index;
 }catch(error){if(signal?.aborted)throw error;const saved=restore<Index>('daily-dose-index');if(saved)return validateIndex(saved);throw error;}
}
export async function loadEdition(entry:Entry,signal?:AbortSignal):Promise<Edition>{
 try{const row=validateEdition(await get<Edition>(entry.path,signal));if(row.edition_date!==entry.edition_date)throw Error('Archive date mismatch');save('daily-dose-last-edition',row);return row;}
 catch(error){if(signal?.aborted)throw error;const saved=restore<Edition>('daily-dose-last-edition');if(saved?.edition_date===entry.edition_date)return validateEdition(saved);throw error;}
}
export const loadVocabulary=(index:Index,signal?:AbortSignal)=>Promise.all(index.vocabulary.map(v=>get<Edition[]>(v.path,signal))).then(years=>years.flat().map(validateEdition));
export async function loadCorrections(index:Index,signal?:AbortSignal):Promise<Correction[]>{
 const rows=await get<Correction[]>(index.corrections,signal);
 if(!Array.isArray(rows)||rows.some(c=>!c||typeof c.edition_date!=='string'||typeof c.explanation!=='string'||!safeExternalUrl(c.source_url)||!Number.isFinite(Date.parse(c.created_at))))throw Error('Invalid corrections');
 return rows;
}
export function readingMinutes(sections:{items:Article[]}[]):number{
 const text=sections.flatMap(s=>s.items).flatMap(a=>[a.headline||a.term,a.summary,a.context,a.term?undefined:a.why_it_matters,a.translation,a.example,a.usage_context,a.synonyms,a.common_mistake]).filter((v):v is string=>typeof v==='string'&&v.trim().length>0).join(' ');
 return Math.max(1,Math.ceil((text.match(/\S+/g)?.length||0)/200));
}
export function parisDay(date=new Date()):string{
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date);
 const value=(name:string)=>parts.find(p=>p.type===name)?.value;
 return `${value('year')}-${value('month')}-${value('day')}`;
}
