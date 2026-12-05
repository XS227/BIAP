import test from 'node:test';
import assert from 'node:assert/strict';
const { HELP_GUIDES, guideForPath, AI_ANALYSIS_SERVER_ROUTE_AVAILABLE, NO_INVENTED_NUMBERS } = await import('../src/lib/help-guides.ts');
const fs = await import('node:fs');

const SCREENS = ['/', '/global', '/market', '/kiasha', '/portfolio', '/stock/', '/modules', '/module', '/data-connect', '/orders', '/track-record', '/audit', '/broker', '/credit-lab', '/favorites', '/profile', '/more', '/ai-analysis'];
const PERSIAN = /[؀-ۿ]/;

test('every Global screen has the three-part English guide', () => {
  for (const key of SCREENS) {
    const g = HELP_GUIDES[key];
    assert.ok(g, key);
    assert.ok(g.title && g.does && g.sources.length >= 1 && g.items.length >= 2, `${key} incomplete`);
    for (const it of g.items) assert.ok(it.label && it.meaning && it.read, `${key}: ${it.label}`);
    assert.doesNotMatch(JSON.stringify(g), PERSIAN, `${key} has Persian text: help is English only`);
  }
  assert.match(NO_INVENTED_NUMBERS, /never fills missing values with invented numbers/);
  assert.equal(guideForPath('/stock/AAPL').title, 'Stock page');
  assert.equal(guideForPath('/index').title, 'Home');
});

test('the stock guide explains every agent card and badge', () => {
  const text = JSON.stringify(HELP_GUIDES['/stock/']);
  for (const w of ['LOW / MEDIUM / HIGH / CRITICAL', 'FULL', 'PARTIAL', 'calibration', 'STRONG / STABLE / WEAK / DETERIORATING', 'vs sector', 'PASS', 'BLOCK', 'official scan', 'live']) assert.ok(text.includes(w), w);
});

test('"research tool, not investment advice" is on the investment screens', () => {
  for (const key of ['/market', '/kiasha', '/portfolio', '/stock/', '/track-record', '/audit', '/broker']) assert.equal(HELP_GUIDES[key].advice, true, key);
});

test('AI Company Analysis stays hidden in More until the server route exists', () => {
  assert.equal(AI_ANALYSIS_SERVER_ROUTE_AVAILABLE, false);
  assert.match(fs.readFileSync(new URL('../src/app/more.tsx', import.meta.url), 'utf8'), /AI_ANALYSIS_SERVER_ROUTE_AVAILABLE\?\[/);
});
