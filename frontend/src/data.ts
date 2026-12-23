export type Article={id:string;headline:string;category:string;summary:string;context?:string;why_it_matters:string;event_date:string|null;source_ids:string[];image?:{url:string;alt:string;credit:string;source_url:string;license:string;caption?:string;license_url?:string};term?:string;translation?:string;example?:string;usage_context?:string;synonyms?:string;common_mistake?:string};
export type Source={id:string;publisher:string;url:string;published_at:string;author?:string;license?:string;license_url?:string;title?:string};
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
function validateEdition(value:Edition){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(value.edition_date)||!Number.isFinite(Date.parse(value.published_at))||!Array.isArray(value.payload?.sections)||!Array.isArray(value.payload?.sources))throw Error('Invalid edition snapshot');
 return value;
}
export async function loadIndex(signal?:AbortSignal):Promise<Index>{
 try{
  const index=await get<Index>('/data/index.json',signal);
  if(index.version!==1||!Array.isArray(index.editions)||!Array.isArray(index.vocabulary)||!index.latest||!safePath(index.latest.path))throw Error('Invalid archive index');
  save('daily-dose-index',index);return index;
 }catch(error){if(signal?.aborted)throw error;const saved=restore<Index>('daily-dose-index');if(saved?.version===1&&saved.latest&&safePath(saved.latest.path))return saved;throw error;}
}
export async function loadEdition(entry:Entry,signal?:AbortSignal):Promise<Edition>{
 try{const row=validateEdition(await get<Edition>(entry.path,signal));if(row.edition_date!==entry.edition_date)throw Error('Archive date mismatch');save('daily-dose-last-edition',row);return row;}
 catch(error){if(signal?.aborted)throw error;const saved=restore<Edition>('daily-dose-last-edition');if(saved?.edition_date===entry.edition_date)return validateEdition(saved);throw error;}
}
export const loadVocabulary=(index:Index,signal?:AbortSignal)=>Promise.all(index.vocabulary.map(v=>get<Edition[]>(v.path,signal))).then(years=>years.flat().map(validateEdition));
export const loadCorrections=(index:Index,signal?:AbortSignal)=>get<Correction[]>(index.corrections,signal);
export function readingMinutes(sections:{items:Article[]}[]):number{
 const text=sections.flatMap(s=>s.items).flatMap(a=>[a.headline||a.term,a.summary,a.context,a.term?undefined:a.why_it_matters,a.translation,a.example,a.usage_context,a.synonyms,a.common_mistake]).filter((v):v is string=>typeof v==='string'&&v.trim().length>0).join(' ');
 return Math.max(1,Math.ceil((text.match(/\S+/g)?.length||0)/200));
}
export function parisDay(date=new Date()):string{
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Paris',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date);
 const value=(name:string)=>parts.find(p=>p.type===name)?.value;
 return `${value('year')}-${value('month')}-${value('day')}`;
}
