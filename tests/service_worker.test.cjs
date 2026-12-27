const {test}=require('node:test');const assert=require('node:assert/strict');const vm=require('node:vm');const fs=require('node:fs');const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../web/sw.js'),'utf8');
function setup({failPut=false,fetchFails=false}={}) {
 const events={},deleted=[],writes=[],matches=[];let skipped=0; const response={ok:true,status:200,clone(){return this}}; const cached={cached:true};
 const cache={addAll:async()=>{},put:async(k,v)=>{writes.push(typeof k==='string'?k:k.url);if(failPut)throw Error('quota')},match:async(k,options)=>{matches.push([typeof k==='string'?k:k.url,options]);return cached}};
 const self={location:{origin:'https://fixture.invalid'},registration:{scope:'https://fixture.invalid/dict/'},addEventListener:(name,fn)=>events[name]=fn,skipWaiting:()=>{skipped++;return Promise.resolve()},clients:{claim:async()=>{}}};
 const caches={open:async()=>cache,keys:async()=>['other-app-v1','morad-persian-dictionary-v4','morad-persian-dictionary-%2Fdict%2F-v5','morad-persian-dictionary-%2Fother%2F-v5','morad-persian-dictionary-%2Fdict%2F-v6'],delete:async(k)=>{deleted.push(k)}};
 vm.runInNewContext(source,{self,caches,URL,Response:{error:()=>({error:true})},fetch:async()=>{if(fetchFails)throw Error('offline');return response}});
 function trigger(name,request){let promise;events[name]({request,waitUntil:x=>promise=x,respondWith:x=>promise=x});return promise}
 const req=(url,mode='cors',pack=false)=>({method:'GET',url,mode,headers:{get:k=>pack&&k==='X-Dictionary-Offline-Pack'?'1':null}});return {trigger,req,deleted,writes,matches,response,cached,get skipped(){return skipped}};
}
test('activation retains unrelated same-origin cache',async()=>{let x=setup();await x.trigger('activate');assert.ok(!x.deleted.includes('other-app-v1'));assert.ok(x.deleted.includes('morad-persian-dictionary-%2Fdict%2F-v5'));assert.ok(!x.deleted.includes('morad-persian-dictionary-%2Fother%2F-v5'));assert.ok(!x.deleted.includes('morad-persian-dictionary-v4'));});
test('worker does not intercept unrelated site route',()=>{let x=setup();assert.equal(x.trigger('fetch',x.req('https://fixture.invalid/other/private.json')),undefined);});
test('cache quota failure does not hide a successful network response',async()=>{let x=setup({failPut:true});assert.equal(await x.trigger('fetch',x.req('https://fixture.invalid/dict/data/index/06a9.json')),x.response);});
test('navigation with a search query is not cached under the query',async()=>{let x=setup();assert.equal(await x.trigger('fetch',x.req('https://fixture.invalid/dict/?q=private','navigate')),x.response);assert.ok(x.writes.every(k=>!k.includes('?q=')));});
test('update install waits for owner or old clients to close',async()=>{let x=setup();await x.trigger('install');assert.equal(x.skipped,0);});

test('explicit pack downloads have one owner of cache writes, retaining network and offline outcomes',async()=>{
 const x=setup(), y=setup({fetchFails:true}), n=256;
 for(let i=0;i<n;i++){
   const url='https://fixture.invalid/dict/data/entries/'+i+'.json';
   assert.equal(await x.trigger('fetch',x.req(url,'cors',true)),x.response)
   assert.equal(await y.trigger('fetch',y.req(url,'cors',true)),y.cached)
 }
 assert.equal(x.writes.length,0,'page owns pack cache writes')
 assert.equal(y.matches.length,n)
 const normal='https://fixture.invalid/dict/data/index/006a.json';
 await x.trigger('fetch',x.req(normal));
 assert.deepEqual(x.writes,[normal],'normal lookup still refreshes cache')
});
