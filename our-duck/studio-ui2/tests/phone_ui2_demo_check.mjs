// Phone Controller check against a running demo (added 2026-12-08 per Dhruv, ui2 phone screens). Not part of
// run_tests.py: start the ui2 demo first (ours-ui2/demo_ui2.sh, :8092), then
//   SP_DIR=<scratch dir> STUDIO_EDGE=<Chrome for Testing binary> node tests/phone_ui2_demo_check.mjs <shots dir>
// Opens m.html straight onto #/pad (the case that lost "drive open" before 8 Dec), presses Walk, drags Move, Turn
// and Head, holds a routine, presses Stop, and checks what the page sent and that the duck refused / dropped nothing.
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync, mkdtempSync } from 'node:fs';
import { join } from 'node:path';
const out = process.argv[2]; mkdirSync(out, { recursive: true });
const port = 9800 + Math.floor(Math.random() * 150);
const prof = mkdtempSync(join(process.env.SP_DIR, 'ctlprof-'));
const chrome = spawn(process.env.STUDIO_EDGE, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, '--no-first-run',
  '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
for (let i = 0; i < 80; i++) { try { await (await fetch(`http://127.0.0.1:${port}/json/version`)).json(); break; } catch { await sleep(150); } }
const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r, { once: true }));
let id = 0; const pend = new Map(); const errs = [];
ws.addEventListener('message', (e) => { const m = JSON.parse(e.data); if (pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errs.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text); });
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; pend.set(i, (m) => (m.error ? rej(Error(JSON.stringify(m.error))) : res(m.result))); ws.send(JSON.stringify({ id: i, method, params })); });
const js = async (expression) => { const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true }); if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result?.value; };
const shot = async (name) => { const s = await send('Page.captureScreenshot', { format: 'png' }); writeFileSync(join(out, name + '.png'), Buffer.from(s.data, 'base64')); };
const waitFor = async (expr, what, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await js(expr)) return true; await sleep(150); } await shot('timeout'); throw Error('timeout: ' + what); };
const results = [];
const ok = (cond, what) => { results.push(`${cond ? 'PASS' : 'FAIL'}  ${what}`); };
await send('Runtime.enable'); await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
// record every pad.op the page sends
await send('Page.addScriptToEvaluateOnNewDocument', { source: `window.__poses=[];window.__bad=[];{const W=window.WebSocket;const X=function(...a){const w=new W(...a);w.addEventListener('message',(e)=>{try{const m=JSON.parse(e.data);if(m.t==='state'&&m.posture)window.__poses.push(m.posture);if(m.id&&(m.ok===false||(m.data&&m.data.dropped)))window.__bad.push(m.error||m.reason||(m.data&&m.data.dropped)||'?')}catch(x){}});return w};X.prototype=W.prototype;for(const k of ['CONNECTING','OPEN','CLOSING','CLOSED'])X[k]=W[k];window.WebSocket=X}window.__ops=[];const _s=WebSocket.prototype.send;WebSocket.prototype.send=function(d){try{const m=JSON.parse(d);if(m&&m.name==='pad.op')window.__ops.push({t:performance.now(),...(m.args||{})})}catch(e){}return _s.call(this,d)};` });
await send('Page.navigate', { url: 'http://127.0.0.1:8092/m.html#/pad' });
await waitFor(`document.querySelector('.ui2-m-steps li.on')`, 'duck state shown');
const stepNow = () => js(`document.querySelector('.ui2-m-steps li.on')?.textContent`);
results.push('start step: ' + await stepNow());
const center = async (sel) => js(`(() => { const r = document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
const touch = async (type, pts) => send('Input.dispatchTouchEvent', { type, touchPoints: pts });
const ops = () => js('window.__ops.map((o) => o.op + (o.mode ? ":" + o.mode : "") + (o.id ? ":" + o.id : "") + (o.ly !== undefined ? ` ly=${o.ly.toFixed(2)} lx=${o.lx.toFixed(2)} rx=${o.rx.toFixed(2)}` : ""))');
const clearOps = () => js('window.__ops.length = 0');
// if sitting / limp, stand first
if ((await stepNow()) === 'Limp') { await js(`[...document.querySelectorAll('.ui2-m-acts button')].find(b => b.textContent === 'Stand up').click()`); await waitFor(`document.querySelector('.ui2-m-steps li.on')?.textContent === 'Standing'`, 'standing', 30000); }
// 1) Walk -> ready
await clearOps();
await js(`[...document.querySelectorAll('.ui2-m-acts button')].find(b => b.textContent === 'Walk').click()`);
await waitFor(`document.querySelector('.ui2-m-steps li.on')?.textContent === 'Ready to walk'`, 'ready to walk after Walk', 30000);
ok(true, 'Walk -> Ready to walk; sent: ' + (await ops()).slice(0, 4).join(', '));
// 2) Move pad: drag up and hold
await clearOps();
let c = await center('.ui2-m-stick.move .pad');
await touch('touchStart', [{ x: c.x, y: c.y, id: 1 }]);
for (let i = 1; i <= 6; i++) { await touch('touchMove', [{ x: c.x, y: c.y - i * 10, id: 1 }]); await sleep(60); }
await sleep(700);
const midMove = await js(`window.__poses.slice(-3).join(',')`);
await shot('move-held');
await touch('touchEnd', []);
await sleep(400);
let o = await ops();
const sticks = o.filter((x) => x.startsWith('sticks:drive'));
ok(sticks.length >= 4 && /ly=-/.test(sticks.at(-1)), `Move pad sends drive sticks forward (${sticks.length} frames, last "${sticks.at(-1)}")`);
ok(o.at(-1) === 'stop', `release sends stop (last op "${o.at(-1)}")`);
results.push('posture while Move held (the demo robotd reports policy, the real one walking): ' + midMove);
results.push('refused / dropped so far: ' + JSON.stringify(await js('window.__bad.slice(0, 6)')));
// 3) Turn bar
await clearOps();
c = await center('.ui2-m-stick.turn .pad');
await touch('touchStart', [{ x: c.x, y: c.y, id: 2 }]);
for (let i = 1; i <= 5; i++) { await touch('touchMove', [{ x: c.x + i * 12, y: c.y + 30, id: 2 }]); await sleep(60); }
await sleep(400); await touch('touchEnd', []); await sleep(400);
o = await ops();
const tf = o.filter((x) => x.startsWith('sticks:drive'));
ok(tf.length >= 2 && /rx=0\.[1-9]|rx=1\.00/.test(tf.at(-1)) && /ly=0\.00/.test(tf.at(-1)), `Turn bar sends rx only (last "${tf.at(-1)}")`);
// 4) Head pad: head mode while held
await clearOps();
c = await center('.ui2-m-stick.head .pad');
await touch('touchStart', [{ x: c.x, y: c.y, id: 3 }]);
for (let i = 1; i <= 4; i++) { await touch('touchMove', [{ x: c.x - i * 6, y: c.y - i * 6, id: 3 }]); await sleep(60); }
await sleep(500);
const note = await js(`document.querySelector('.ui2-m-headnote')?.textContent || ''`);
await touch('touchEnd', []); await sleep(400);
o = await ops();
ok(o[0] === 'mode:head', `Head press switches to head mode first (first op "${o[0]}")`);
ok(o.some((x) => x.startsWith('sticks:head')), 'Head drag sends head-mode sticks');
const iStop = o.lastIndexOf('stop'), iDrive = o.lastIndexOf('mode:drive');
ok(iStop >= 0 && iDrive > iStop, `Head release: stop, then back to drive (${o.slice(-2).join(', ')})`);
ok(/Head mode/.test(note), 'head-mode note shows while held');
// 5) Routines: hold one
await js(`[...document.querySelectorAll('.ui2-m-tabs button')].find(b => b.textContent === 'Routines').click()`);
await sleep(400);
const firstOk = await js(`(() => { const b = [...document.querySelectorAll('.ui2-m-item.hold')].find(x => !x.disabled); if (!b) return null; b.id = 'rt-under-test'; return b.textContent; })()`);
if (firstOk) {
  await clearOps();
  c = await center('#rt-under-test');
  await touch('touchStart', [{ x: c.x, y: c.y, id: 4 }]);
  await sleep(900);
  await shot('routine-held');
  await touch('touchEnd', []); await sleep(500);
  o = await ops();
  ok(o[0] && o[0].startsWith('action_start'), `routine "${firstOk}" starts on press (${o[0]})`);
  ok(o.filter((x) => x === 'action_hold').length >= 3, `keeps it alive while held (${o.filter((x) => x === 'action_hold').length} holds)`);
  ok(o.includes('action_stop'), `release stops it: ${o.slice(-2).join(', ')}`);
} else results.push('SKIP  no routine enabled: ' + await js(`document.querySelector('.ui2-m-item.hold')?.title || 'none'`));
// 6) Stop
await clearOps();
await js(`[...document.querySelectorAll('.ui2-m-acts button')].find(b => b.textContent === 'Stop').click()`);
await waitFor(`document.querySelector('.ui2-m-steps li.on')?.textContent === 'Standing'`, 'standing after Stop', 30000);
ok(true, 'Stop -> Standing; sent: ' + (await ops()).slice(0, 3).join(', '));
await shot('end');
const bad = await js('window.__bad.slice()');
ok(bad.length === 0, 'the duck refused or dropped nothing: ' + JSON.stringify(bad.slice(-6)));
console.log(results.join('\n'));
console.log('page errors:', errs.length ? errs.slice(0, 3) : 'none');
if (errs.length || results.some((r) => r.startsWith('FAIL'))) process.exitCode = 1;
ws.close(); chrome.kill();
