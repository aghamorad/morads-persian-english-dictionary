/* Only generated JSON; serve the specified index.html (not a lexicon or an app
   data directory). No installed profile, external host, or service worker. */
'use strict';
const fs = require('node:fs'), path = require('node:path'), os = require('node:os'),
      http = require('node:http');
const {spawn, execFileSync} = require('node:child_process'), assert = require('node:assert/strict');
const html = fs.readFileSync(process.argv[2] || path.join(__dirname, '../web/index.html'));
const baseline = process.argv.includes('--baseline'), wait = ms => new Promise(r => setTimeout(r, ms));
const letters = [...'ابتثجچحخدذرزژسشصضطظع'];
const code = c => c.codePointAt(0).toString(16).padStart(4, '0'), pad = i => String(i).padStart(5, '0');
const fetchCount = new Map();
function payload(url) {
  if (url === '/dict/') return ['text/html;charset=utf-8', html];
  const p = url.replace('/dict/data/', '');
  const names = letters.map(code);
  if (p === 'manifest.json')
    return [
      'application/json',
      JSON.stringify({entries: 50000, lookup_terms: 50000, index_shards: names, entry_shards: names})
    ];
  if (p === 'thesaurus/manifest.json')
    return ['application/json', JSON.stringify({entries: 10000, total_terms: 10000, shards: ['a']})];
  if (p === 'thesaurus/headwords.json')
    return ['application/json', JSON.stringify(Array.from({length: 10000}, (_, i) => 'alpha' + pad(i)))];
  if (p === 'thesaurus/a.json')
    return [
      'application/json', JSON.stringify({alpha: [{w: 'ALPHA', s: [['alpha00001', 'word synthetic']]}]})
    ];
  const m = /^(index|entries)\/([a-f0-9]+)\.json$/.exec(p);
  if (!m) return [];
  const c = String.fromCodePoint(parseInt(m[2], 16));
  if (!letters.includes(c)) return [];
  const rows = c === letters[0] ? 20000 : 800, obj = {};
  for (let i = rows - 1; i >= 0; i--) {
    const key = c + 'نمونه' + pad(i);
    if (m[1] === 'index')
      obj[key] = key;
    else
      obj[key] = {
        word: key,
        pos: ['noun'],
        sources: {Synthetic: ['example ' + key + ' sample bilingual '.repeat(5)]}
      };
  }
  if (m[1] === 'entries' && c === letters[0]) {
    obj[c + 'نمونه00000'].sources = {
      A: Array.from({length: 6001}, (_, i) => 'meaning-' + i),
      B: Array.from({length: 5999}, (_, i) => 'meaning-' + (6001 + i))
    };
  }
  return ['application/json', JSON.stringify(obj)];
}
(async () => {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'dict-lookup-lean-'));
  const server = http.createServer((req, res) => {
    const u = new URL(req.url, 'http://127.0.0.1'), [type, body] = payload(u.pathname);
    if (!type) {
      res.writeHead(404);
      res.end();
      return
    }
    fetchCount.set(u.pathname, (fetchCount.get(u.pathname) || 0) + 1);
    res.writeHead(200, {'content-type': type, 'cache-control': 'no-store'});
    res.end(body);
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const origin = 'http://127.0.0.1:' + server.address().port;
  const chrome = spawn(
      '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      [
        '--headless=new', '--disable-sync', '--disable-component-update', '--disable-background-networking',
        '--disable-extensions', '--no-default-browser-check', '--no-first-run',
        '--proxy-server=http://127.0.0.1:9', '--proxy-bypass-list=127.0.0.1',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--user-data-dir=' + profile,
        '--remote-debugging-pipe', 'about:blank'
      ],
      {stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe']});
  let id = 0, buf = '', ses;
  const callbacks = new Map();
  chrome.once('exit', () => {
    for (const [, reject] of callbacks.values()) reject(Error('isolated browser exited'));
    callbacks.clear();
  });
  const send = (method, params = {}, sessionId = ses) => new Promise((yes, no) => {
    const n = ++id;
    callbacks.set(n, [yes, no]);
    chrome.stdio[3].write(JSON.stringify({id: n, method, params, ...(sessionId && {sessionId})}) + '\0')
  });
  chrome.stdio[4].on('data', d => {
    buf += d.toString();
    let i;
    while ((i = buf.indexOf('\0')) >= 0) {
      const p = JSON.parse(buf.slice(0, i));
      buf = buf.slice(i + 1);
      if (p.id && callbacks.has(p.id)) {
        const [ok, no] = callbacks.get(p.id);
        callbacks.delete(p.id);
        p.error ? no(Error(p.error.message)) : ok(p.result)
      }
    }
  });
  const ev = async expression => {
    const p = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true});
    if (p.exceptionDetails) throw Error(p.exceptionDetails.exception?.description || p.exceptionDetails.text);
    return p.result.value
  };
  const timeout = setTimeout(() => {
    chrome.kill('SIGKILL');
    process.exitCode = 2
  }, 90000);
  try {
    const t = await send('Target.createTarget', {url: 'about:blank'});
    ses = (await send('Target.attachToTarget', {targetId: t.targetId, flatten: true})).sessionId;
    await send('Page.enable');
    await send(
        'Emulation.setDeviceMetricsOverride', {width: 400, height: 800, deviceScaleFactor: 1, mobile: false});
    await send('Page.addScriptToEvaluateOnNewDocument', {
      source: `delete Navigator.prototype.serviceWorker;
    window.sorts=window.allocRows=window.headSets=0;
    const sort=Array.prototype.sort,push=Array.prototype.push,S=Set;
    Array.prototype.sort=function(...a){if(this.length>=19000)sorts++;return sort.apply(this,a)};
    Array.prototype.push=function(...a){if(a[0]&&typeof a[0]==='object'&&a[0].source==='A'&&a[0].text?.startsWith('meaning-'))allocRows++;return push.apply(this,a)};
    window.Set=class extends S{constructor(a){super(a);if(a?.length===10000)headSets++}};
    `
    });
    await send('Page.navigate', {url: origin + '/dict/'});
    for (let i = 0; i < 100; i++) {
      if (await ev('typeof manifest!=="undefined"&&!!manifest')) break;
      await wait(30)
    }
    assert.ok(await ev('!!manifest'));
    const proc = async () => {
      const info =
          (await send('SystemInfo.getProcessInfo', {}, null)).processInfo.filter(r => r.type === 'renderer');
      return {
        cpu: info.reduce((s, r) => s + r.cpuTime, 0),
            rss: info.reduce(
                (s, r) => s +
                    Number(execFileSync('ps', ['-o', 'rss=', '-p', String(r.id)], {encoding: 'utf8'}).trim()),
                0)
      }
    };
    const results = [];
    for (let n = 0; n < 3; n++)
      results.push(await ev(
          `(async()=>{query.value='انمونه';await lookup();const t=performance.now(),o=sorts;for(let i=0;i<30;i++){query.value='انمونه0'+(i%2?'0':'1');await lookup()}
      const suggestions=[...document.querySelectorAll('#results .suggestions button')].map(e=>e.textContent);
      const ms=performance.now()-t;query.value='انمونه00000';await lookup();const a=allocRows,t2=performance.now();
      for(let i=0;i<40;i++){currentMeaningPage=(i%2?1500:2999);renderEntry()}
      const values=[...results.querySelectorAll('li')].map(e=>e.textContent), starts=[...results.querySelectorAll('ol')].map(e=>e.start);
      return {ms,sorts:sorts-o,meaningMs:performance.now()-t2,allocRows:allocRows-a,values,starts,suggestions};
    })()`));
    const setCount = await ev(
        '(async()=>{await Promise.all(Array.from({length:12},()=>ensureThesaurus()));return headSets})()');
    for (const x of results) {
      assert.deepEqual(x.values, ['meaning-6000', 'meaning-6001', 'meaning-6002', 'meaning-6003']);
      assert.deepEqual(x.starts, [6001, 6002]);
      assert.equal(x.suggestions.length, 8);
      assert.equal(x.suggestions[0], 'انمونه00000')
    }
    const failureResize = await ev(`(async()=>{
      // A valid search is followed by a missing shard in each pane.
      // Simulate the same matchMedia change that resizing a phone dispatches.
      query.value='انمونه00001';await lookup();
      thesQuery.value='ALPHA';await lookupThesaurus();
      const f=window.fetch;
      window.fetch=url=>String(url).endsWith('/0628.json')||String(url).endsWith('/b.json')
        ? Promise.resolve(new Response('missing',{status:404})) : f.call(window,url);
      try {
        query.value='بنمونه00001';await lookup();
        thesQuery.value='bad-fixture';await lookupThesaurus();
        const unavailable=()=>status.textContent==='Lookup unavailable'&&thesStatus.textContent==='Lookup unavailable'
          && !results.querySelector('h2')&&!thesResults.querySelector('h2');
        if(!unavailable())throw Error('fixture failed to exercise unavailable');
        MOBILE_MQ.dispatchEvent(new Event('change'));
        return unavailable();
      } finally {window.fetch=f}
    })()`);
    const before = await proc(), start = Date.now();
    let maxRss = 0;
    for (const c of letters) {
      const k = c + 'نمونه00001';
      assert.equal(
          await ev(`(async()=>{query.value=${
              JSON.stringify(k)};await lookup();return results.querySelector('h2')?.textContent})()`),
          k);
      maxRss = Math.max(maxRss, (await proc()).rss);
    }
    const end = await proc();
    await send('HeapProfiler.collectGarbage');
    const heap = await send('Runtime.getHeapUsage');
    const post = await proc();
    const idleT = Date.now();
    await wait(5100);
    const idle = await proc();
    const idleWall = Date.now() - idleT;
    // A cold revisit may reparse its original response but must not need a connection.
    const countBefore = [...fetchCount.values()].reduce((s, n) => s + n, 0);
    await send(
        'Network.emulateNetworkConditions',
        {offline: true, latency: 0, downloadThroughput: 0, uploadThroughput: 0});
    const coldStart = await proc();
    const cold = await ev(`(async()=>{
      const durations=[];
      for(let i=0;i<4;i++){
        const key=(i%2?'ب':'ا')+'نمونه00001',t=performance.now();
        query.value=key;await lookup();
        if(results.querySelector('h2')?.textContent!==key)throw Error('cold entry changed');
        durations.push(performance.now()-t);
      }
      return durations;
    })()`);
    const coldEnd = await proc();
    assert.equal([...fetchCount.values()].reduce((s, n) => s + n, 0), countBefore);
    // Cold and hot reuse, failure-then-retry, rapid A/B/A ownership and
    // malformed JSON must not poison another key. These are synthetic
    // in-page responses only, including when Chromium is offline.
    const race = await ev(`(async()=>{
      const real=window.fetch, calls={}, callbacks={};
      window.fetch=url=>new Promise(resolve=>{calls[url]=(calls[url]||0)+1;callbacks[url]=resolve});
      const a='data/entries/fffa.json',b='data/entries/fffb.json',bad='data/entries/fffc.json';
      try {
        const first=json(a), other=json(b), joined=json(a);
        callbacks['./'+b](new Response('{"which":"B"}'));await other;
        callbacks['./'+a](new Response('{"which":"A"}'));const one=await first,two=await joined;
        const failing=json(bad);callbacks['./'+bad](new Response('not json'));
        let failed=false;try{await failing}catch{failed=true}
        const retry=json(bad);callbacks['./'+bad](new Response('{"ok":true}'));
        const ok=await retry,again=await json(b);
        return {counts:[calls['./'+a],calls['./'+b],calls['./'+bad]],failed,joined:one===two,
                 retry:ok.ok,again:again.which};
      } finally {window.fetch=real}
    })()`);
    assert.deepEqual(race, {counts: [1, 1, 2], failed: true, joined: true, retry: true, again: 'B'});
    // Switching to desktop preserves all meanings, even those never paged
    // through on mobile. Check each node and each source's global offset.
    await send(
        'Emulation.setDeviceMetricsOverride',
        {width: 1200, height: 800, deviceScaleFactor: 1, mobile: false});
    assert.ok(await ev(`(async()=>{query.value='انمونه00000';await lookup();
      const items=[...results.querySelectorAll('li')],starts=[...results.querySelectorAll('ol')].map(e=>e.start);
      return items.length===12000 && items.every((e,i)=>e.textContent==='meaning-'+i) &&
        starts.join(',')==='1,6002' && !results.querySelector('.pager')})()`));
    console.log(JSON.stringify({
      results: results.map(({values, starts, suggestions, ...rest}) => rest),
      headSets: setCount, failureResize,
      traversalCpuMs: (end.cpu - before.cpu) * 1000,
      traversalMs: idleT - start,
      heapAfterGC: heap.usedSize,
      rssPeakSampleKiB: maxRss,
      rssAfterGCKiB: post.rss,
      idleMs: idleWall,
      idleCpuMs: (idle.cpu - post.cpu) * 1000,
      fetches: countBefore,
      coldMs: cold,
      coldCpuMs: (coldEnd.cpu - coldStart.cpu) * 1000,
      race,
      all12000: true
    }));
    if (!baseline) {
      for (const x of results) {
        assert.equal(x.sorts, 0);
        assert.equal(x.allocRows, 0)
      }
      assert.equal(setCount, 1);
      assert.equal(failureResize,true,"A resize must not resurrect stale failed entries")
    }
  } finally {
    clearTimeout(timeout);
    chrome.kill();
    await new Promise(r => chrome.exitCode !== null || chrome.signalCode !== null ? r() : chrome.once('exit', r));
    server.close();
    fs.rmSync(profile, {recursive: true, force: true, maxRetries: 3});
  }
})().catch(e => {
  console.error(e);
  process.exitCode = 1
});
