import {readFileSync,readdirSync,existsSync,writeFileSync,mkdirSync} from 'node:fs';
import {resolve} from 'node:path';
const root=resolve(import.meta.dirname,'..');
const lock=JSON.parse(readFileSync(resolve(root,'package-lock.json'),'utf8'));
const notices=['Daily Dose — application and dependency licenses',readFileSync(resolve(root,'../LICENSE'),'utf8'),readFileSync(resolve(root,'../THIRD_PARTY_NOTICES.md'),'utf8'),readFileSync(resolve(root,'../CONTENT_LICENSES.md'),'utf8')];
for(const [path,info] of Object.entries(lock.packages||{}).sort()){
 if(!path)continue;
 const directory=resolve(root,path);if(!existsSync(directory))continue;
 const pkg=JSON.parse(readFileSync(resolve(directory,'package.json'),'utf8'));
 notices.push(`\n${'='.repeat(72)}\n${pkg.name} ${pkg.version}\nDeclared license: ${pkg.license||info.license||'See package license'}\n`);
 const files=readdirSync(directory).filter(name=>/^(licen[sc]e|notice|copying)(\..*)?$/i.test(name));
 for(const file of files)notices.push(readFileSync(resolve(directory,file),'utf8'));
 if(!files.length)notices.push('License metadata recorded above; upstream source: '+(typeof pkg.repository==='string'?pkg.repository:pkg.repository?.url||'npm package registry'));
}
mkdirSync(resolve(root,'public'),{recursive:true});writeFileSync(resolve(root,'public/third-party-notices.txt'),notices.join('\n\n'));
console.log('Dependency notices generated from installed package license files.');
