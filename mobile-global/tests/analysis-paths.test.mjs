import test from 'node:test';
import assert from 'node:assert/strict';
const P = await import('../src/lib/analysis-paths.ts');

test('exactly three independent paths with distinct ids and titles', () => {
  assert.deepEqual(P.ANALYSIS_PATHS.map((p) => p.id), ['listed', 'smb', 'manual']);
  assert.deepEqual(P.ANALYSIS_PATHS.map((p) => p.title), ['Listed Companies', 'Small & Medium Businesses', 'Manual Financial Analysis']);
  assert.equal(new Set(P.ANALYSIS_PATHS.map((p) => p.title)).size, 3);
});

test('only the listed path needs a share price; the private paths say so and need the server flag', () => {
  for (const p of P.ANALYSIS_PATHS) {
    assert.equal(p.needsSharePrice, p.id === 'listed', p.id);
    assert.equal(p.needsSmbServer, p.id !== 'listed', p.id);
  }
});

test('unlisted companies have exactly three ways to bring in data: type, upload Excel/CSV/PDF, accounting API', () => {
  assert.deepEqual(P.DATA_ENTRY_METHODS.map((m) => m.id), ['manual', 'file', 'accounting']);
  const smb = P.pathById('smb');
  for (const m of P.DATA_ENTRY_METHODS) assert.ok(smb.actions.some((a) => a.route === m.route), m.id);
  assert.match(P.DATA_ENTRY_METHODS[1].title, /Excel/); assert.match(P.DATA_ENTRY_METHODS[1].title, /PDF/); assert.match(P.DATA_ENTRY_METHODS[2].title, /API/);
});

test('every action route points at a screen that exists and manual analysis is pinned to the financial-health module', async () => {
  const fs = await import('node:fs'); const url = await import('node:url'); const path = await import('node:path');
  const appDir = path.join(path.dirname(url.fileURLToPath(import.meta.url)), '../src/app');
  const screens = new Set(fs.readdirSync(appDir).map((f) => f.replace(/\.tsx$/, '')));
  for (const p of P.ANALYSIS_PATHS) for (const a of p.actions) {
    const name = a.route.split('?')[0].replace(/^\//, '');
    assert.ok(screens.has(name), `${p.id}/${a.id}: no screen ${name}`);
  }
  const manual = P.pathById('manual');
  for (const a of manual.actions.filter((x) => x.route.startsWith('/smb-data') || x.route.startsWith('/smb-results'))) assert.match(a.route, /module=risk/);
});

test('deep link values are validated; a bad link falls back to the form of the financial-health module', () => {
  assert.equal(P.entryModule('kpi'), 'kpi'); assert.equal(P.entryModule('nope'), 'risk'); assert.equal(P.entryModule(undefined), 'risk'); assert.equal(P.entryModule(['kpi']), 'risk');
  assert.equal(P.entryMode('file', 'kpi'), 'file'); assert.equal(P.entryMode('pdf', 'risk'), 'pdf');
  assert.equal(P.entryMode('pdf', 'kpi'), 'form', 'PDF reading exists for financial health only');
  assert.equal(P.entryMode('x', 'risk'), 'form'); assert.equal(P.entryMode(undefined, 'risk'), 'form');
  assert.equal(P.pathById('x'), null);
});

test('no path promises an estimate: the private paths state N/A and no guessing', () => {
  const text = JSON.stringify([P.pathById('smb'), P.pathById('manual')]);
  assert.match(text, /N\/A/); assert.match(text, /nothing is estimated/); assert.doesNotMatch(text, /we estimate|estimated for you|assum(e|ed) (value|zero)/i);
});
