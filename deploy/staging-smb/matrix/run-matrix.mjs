// Runs every listed-company module on the test instance for a set of companies and writes a module x company table.
// Usage: STAGING_TOKEN=... STAGING_URL=http://127.0.0.1:8301 MOBILE_SRC=<repo>/mobile-global/src node --experimental-strip-types --no-warnings --import ./register.mjs run-matrix.mjs <out-dir> [companies.json]
// Uses the app's own TypeScript (audit checks and business modules) unchanged; server routes are called over HTTP. The AI company analysis is NOT run (it calls an external AI service).
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs';
const OUT = process.argv[2] || '.';
const URL_ = (process.env.STAGING_URL || 'http://127.0.0.1:8301').replace(/\/$/, '');
const TOKEN = process.env.STAGING_TOKEN || '';
const COMPANIES = process.argv[3] ? JSON.parse(readFileSync(process.argv[3], 'utf8')) : [];
const BIZ = ['eda', 'sql', 'anomaly', 'forecast', 'kpi-extract', 'business-kpi', 'dashboard', 'governance', 'report', 'swot', 'market-entry', 'journey', 'voc', 'behavior', 'crm', 'campaign', 'pricing', 'plan', 'executive-report', 'financial-model', 'scenario', 'unit', 'mbr'];
const { fetchGlobalModuleData } = await import(new URL('mobile-global/src/lib/global-module-data.ts', 'file://' + process.env.MOBILE_SRC.replace(/mobile-global\/src$/, '')).href);
const { runAudit, isFinancialSector } = await import(new URL('mobile-global/src/lib/audit-analysis.ts', 'file://' + process.env.MOBILE_SRC.replace(/mobile-global\/src$/, '')).href);

async function http(method, path, body, ms = 180000) {
  const t0 = Date.now();
  try {
    const r = await fetch(URL_ + path, { method, headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.timeout(ms) });
    const text = await r.text(); let json = null; try { json = JSON.parse(text); } catch { /* not json */ }
    return { status: r.status, json, text: text.slice(0, 300), ms: Date.now() - t0 };
  } catch (e) { return { status: 0, json: null, text: String(e.message || e).slice(0, 200), ms: Date.now() - t0 }; }
}
const cell = (state, note = '') => ({ state, note: String(note).replace(/\s+/g, ' ').slice(0, 140) });
const inst = (c) => ({ country: c.country, exchange: c.exchange, ticker: c.ticker, name: c.name, currency: c.currency, isin: c.isin || undefined, lei: c.lei || undefined });
function fromHttp(r, okTest) {
  if (r.status === 0) return cell('ERROR', `no answer: ${r.text}`);
  if (r.status >= 400) return cell(r.status === 404 ? 'OFF' : r.status === 422 ? 'NO_DATA' : 'ERROR', `HTTP ${r.status} ${typeof r.json?.detail === 'string' ? r.json.detail : r.text}`);
  return okTest ? okTest(r.json) : cell('OK');
}

const results = {};   // module -> company -> cell
const put = (mod, key, c) => { (results[mod] ||= {})[key] = { ...c }; };
const timings = {};

for (const c of COMPANIES) {
  const key = `${c.country}:${c.ticker}`;
  const t0 = Date.now();
  const a = await http('POST', '/global/analyze', inst(c));
  const A = a.json || {};
  put('Fundamental / decision (analyze)', key, fromHttp(a, (j) => j.call ? cell('OK', `${j.call} score ${j.score ?? '—'} · evidence ${j.evidence?.status ?? '—'}${j.investment ? ' · tier ' + (j.investment.call || j.investment.tier) : ''}`) : cell('NO_DATA', j.reason || 'no call')));
  const agents = A.agents || A.signals || null;
  if (agents && typeof agents === 'object') for (const name of ['fundamental', 'forecast', 'comparison', 'quality', 'liquidity', 'risk']) {
    const v = Array.isArray(agents) ? agents.find((x) => x.agent === name || x.name === name) : agents[name];
    if (v !== undefined) put(`Agent: ${name}`, key, v === null ? cell('NO_DATA', 'no signal') : cell('OK', typeof v === 'object' ? `vote ${v.vote ?? v.score ?? v[0] ?? '—'} conf ${v.confidence ?? v[1] ?? '—'}` : String(v)));
  }
  const r = await http('POST', '/global/risk', inst(c));
  put('Risk Agent', key, fromHttp(r, (j) => j.status === 'OK' && j.level ? cell('OK', `${j.level}${(j.flags || []).length ? ' · ' + j.flags.length + ' flags' : ''}`) : cell('NO_DATA', `${j.status || ''} ${j.level || ''}`.trim() || 'no level')));
  const p = await http('POST', '/global/performance', inst(c));
  put('Performance Agent', key, fromHttp(p, (j) => cell(j.status === 'OK' ? 'OK' : 'NO_DATA', `${j.level || ''} ${j.status || ''}${j.points != null ? ' · ' + j.points + ' pts' : ''}`)));
  const q = new URLSearchParams({ country: c.country, exchange: c.exchange, ticker: c.ticker });
  const ac = await http('GET', `/global/accuracy/stock?${q}`);
  put('Decision Accuracy (stock)', key, fromHttp(ac, (j) => cell(j.n > 0 ? 'OK' : 'NO_DATA', j.n > 0 ? `${j.n} matured decisions` : 'no matured decision cohort yet (by design)')));
  // Audit Analysis: the app's own checks on the stored fundamentals of this analysis
  try {
    const fe = A.fundamentalEvidence || {};
    const rep = runAudit({ values: fe.values || {}, reportPeriod: fe.reportPeriod ?? null, source: fe.sourceProvider ?? null, auditOpinion: A.company?.audit_opinion ?? null, sector: c.sector ?? null, industry: c.industry ?? null,
      financialSector: isFinancialSector(fe.financialSector, c.sector, c.industry), distress: A.distress ?? null });
    const counts = (rep.checks || []).reduce((m, x) => ((m[x.status] = (m[x.status] || 0) + 1), m), {});
    const usable = (rep.checks || []).filter((x) => x.status !== 'INSUFFICIENT_DATA').length;
    put('Audit Analysis', key, cell(usable ? 'OK' : 'NO_DATA', Object.entries(counts).map(([k, v]) => `${k} ${v}`).join(', ')));
  } catch (e) { put('Audit Analysis', key, cell('ERROR', e.message)); }
  // business modules (public issuer baseline), the app's own code
  for (const k of BIZ) {
    try {
      const m = await fetchGlobalModuleData(k, c);
      put(`Module: ${k}`, key, cell(m.available ? 'OK' : 'NO_DATA', m.available ? (m.summary || '').slice(0, 90) : (m.note || m.summary || '').slice(0, 90)));
    } catch (e) { put(`Module: ${k}`, key, cell('ERROR', e.message)); }
  }
  timings[key] = Math.round((Date.now() - t0) / 1000);
  console.error(`done ${key} in ${timings[key]}s`);
}

// market-level modules
const markets = [...new Set(COMPANIES.map((c) => `${c.country}/${c.exchange}`))];
const marketCells = {};
for (const m of markets) {
  const [country, exchange] = m.split('/');
  const rec = await http('GET', `/global/recommendations?${new URLSearchParams({ country, exchange, limit: '50' })}`);
  marketCells[`Kiasha tiers ${m}`] = fromHttp(rec, (j) => cell(Array.isArray(j.rows) && j.rows.length ? 'OK' : 'NO_DATA', `${j.decisionMode || ''} rows ${Array.isArray(j.rows) ? j.rows.length : 0} ${JSON.stringify(j.counts || {})}`));
  const scan = await http('POST', '/global/scan', { country, exchange, topN: 10, batchLimit: 10 }, 280000);
  marketCells[`Kiasha scan ${m}`] = fromHttp(scan, (j) => cell(/COMPLETE|NO_RECOMMENDATION|PARTIAL/.test(j.status || '') ? 'OK' : 'NO_DATA', `${j.status || ''} · deep ${j.deepAnalyzed ?? '—'} of ${j.universeDiscovered ?? '—'} · recs ${j.recommendationCount ?? '—'}`));
}
const pf = await http('POST', '/global/portfolio', { profile: { capital: 100000, baseCurrency: 'EUR', riskTolerance: 'medium', horizon: '5y', maxPositions: Math.min(10, COMPANIES.length) }, instruments: COMPANIES.map(inst), fxToBase: { NOK: 0.085, SEK: 0.088, DKK: 0.134, EUR: 1 } }, 280000);
marketCells['Portfolio Agent (all companies)'] = fromHttp(pf, (j) => cell((j.proposal?.allocations || []).length ? 'OK' : 'NO_DATA', `${(j.proposal?.allocations || []).length} positions, ${j.proposal?.invested_pct ?? '—'}% invested · ${j.proposal?.status || ''}`));

mkdirSync(OUT, { recursive: true });
writeFileSync(`${OUT}/matrix.json`, JSON.stringify({ generatedAt: new Date().toISOString(), companies: COMPANIES.map((c) => `${c.country}:${c.ticker}`), results, marketCells, timings }, null, 1));
console.error('written', OUT);
