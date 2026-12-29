// CDP driver: real clicks and typing in headless Chrome against the web build (test-instance user "tester").
import { spawn } from 'node:child_process';
const SHOT = process.env.SHOT_DIR; if (!SHOT) throw new Error('set SHOT_DIR to a writable folder');
const CHROME = process.env.HOME + '/.cache/ms-playwright/chromium-1260/chrome-linux64/chrome';
const ch = spawn(CHROME, ['--headless=new', '--no-sandbox', '--remote-debugging-port=9333', `--user-data-dir=${SHOT}/prof`, '--window-size=412,2200', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, id = 0; const pend = new Map();
for (let i = 0; i < 40; i++) { try { const t = await (await fetch('http://127.0.0.1:9333/json')).json(); const pg = t.find((x) => x.type === 'page'); if (pg) { ws = new WebSocket(pg.webSocketDebuggerUrl); break; } } catch {} await sleep(250); }
await new Promise((r) => (ws.onopen = r));
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pend.has(d.id)) { pend.get(d.id)(d); pend.delete(d.id); } };
const send = (method, params = {}) => new Promise((r) => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (expr) => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); return r.result?.result?.value; };
await send('Page.enable'); await send('Emulation.setDeviceMetricsOverride', { width: 412, height: 2400, deviceScaleFactor: 1, mobile: true });
const results = []; const check = (n, ok, d = '') => { results.push(!!ok); console.log((ok ? 'PASS ' : 'FAIL ') + n + (ok ? '' : '  [' + d + ']')); };
const go = async (path) => { await send('Page.navigate', { url: 'http://localhost:8302/' + path }); await sleep(3500); };
const text = () => ev('document.body.innerText');
const clickText = (t, exact = true) => ev(`(()=>{const els=[...document.querySelectorAll('[role=button],button,div[tabindex],a')].filter(e=>{const x=(e.innerText||'').trim();return ${exact}?x===${JSON.stringify(t)}:x.includes(${JSON.stringify(t)})});const e=els.sort((a,b)=>a.innerText.length-b.innerText.length)[0];if(!e)return false;e.click();return true})()`);
// type into the n-th input whose preceding label text contains `label`
const fill = (label, value) => ev(`(()=>{const inputs=[...document.querySelectorAll('input')];for(const inp of inputs){let n=inp.parentElement;let lbl='';for(let i=0;i<3&&n&&!lbl;i++){const first=n.firstElementChild;if(first&&first!==inp&&(first.innerText||'').trim())lbl=first.innerText.trim();n=n.parentElement}
 if(lbl.startsWith(${JSON.stringify(label)})){const set=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;set.call(inp,${JSON.stringify(value)});inp.dispatchEvent(new Event('input',{bubbles:true}));return true}}return false})()`);
const shot = async (f) => { const r = await send('Page.captureScreenshot', { format: 'png' }); (await import('node:fs')).writeFileSync(f, Buffer.from(r.result.data, 'base64')); };
const api = (m, p, b) => ev(`fetch('/global/smb${p}',{method:'${m}',headers:{'Content-Type':'application/json'},body:${b ? JSON.stringify(JSON.stringify(b)) : 'undefined'}}).then(r=>r.json().catch(()=>({})))`);
globalThis.H = { SHOT, send, ev, sleep, go, text, clickText, fill, shot, check, api, results };
const script = await import(process.argv[2]); await script.run(globalThis.H);
console.log(`${results.filter(Boolean).length}/${results.length} UI checks passed`);
ch.kill(); process.exit(results.every(Boolean) ? 0 : 1);
