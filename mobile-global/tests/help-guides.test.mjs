import test from 'node:test';
import assert from 'node:assert/strict';
const { HELP_GUIDES, guideForPath, AI_ANALYSIS_SERVER_ROUTE_AVAILABLE, NO_INVENTED_NUMBERS } = await import('../src/lib/help-guides.ts');
const fs = await import('node:fs');

const SCREENS = ['/', '/global', '/market', '/kiasha', '/portfolio', '/stock/', '/modules', '/module', '/data-connect', '/orders', '/track-record', '/audit', '/broker', '/credit-lab', '/favorites', '/profile', '/more', '/ai-analysis', '/accounting'];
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

// Help labels must be the labels the screen really shows (owner 2026-12-05): each item label (split on " / " and ": ") must appear in the screen's source text.
const SCREEN_FILES = {
  '/': ['src/app/index.tsx'], '/global': ['src/app/global.tsx'],
  '/market': ['src/app/market.tsx', 'src/lib/scan-display.ts', 'src/lib/decision-tier.ts'],
  '/kiasha': ['src/app/kiasha.tsx', 'src/lib/scan-display.ts', 'src/lib/decision-tier.ts'],
  '/portfolio': ['src/app/portfolio.tsx', 'src/lib/scan-display.ts'],
  '/stock/': ['src/app/stock/[code].tsx', 'src/components/agent-sections.tsx', 'src/lib/agent-i18n.ts', 'src/lib/decision-tier.ts', 'src/lib/scan-display.ts', 'src/lib/freshness-labels.ts'],
  '/modules': ['src/app/modules.tsx'], '/module': ['src/app/module.tsx'], '/data-connect': ['src/app/data-connect.tsx'], '/orders': ['src/app/orders.tsx'],
  '/track-record': ['src/app/track-record.tsx', 'src/lib/agent-i18n.ts'], '/audit': ['src/app/audit.tsx', 'src/lib/audit-analysis.ts'],
  '/broker': ['src/app/broker.tsx'], '/credit-lab': ['src/app/credit-lab.tsx'], '/favorites': ['src/app/favorites.tsx'],
  '/profile': ['src/app/profile.tsx'], '/more': ['src/app/more.tsx'], '/ai-analysis': ['src/app/ai-analysis.tsx'],
  '/accounting': ['src/app/accounting.tsx'],
};
test('every help label is a label the screen shows', () => {
  assert.deepEqual(Object.keys(SCREEN_FILES).sort(), SCREENS.slice().sort());
  for (const [key, files] of Object.entries(SCREEN_FILES)) {
    const src = files.map((f) => fs.readFileSync(new URL('../' + f, import.meta.url), 'utf8')).join('\n').toLowerCase();
    for (const it of HELP_GUIDES[key].items) {
      for (const part of it.label.split(/ \/ |: /)) {
        const p = part.replace(/\(.*?\)/g, '').trim().toLowerCase();
        assert.ok(p && src.includes(p), `${key}: help label "${part}" is not shown on the screen`);
      }
    }
  }
});

test('Track record help uses the screen\'s exact labels and explains the spread, hit and benchmark rules', () => {
  const labels = HELP_GUIDES['/track-record'].items.map((i) => i.label);
  for (const l of ['BUY mean', 'SELL mean', 'BUY-SELL spread', 'Venue-equal', 'Stock-weighted', 'Excess', 'Benchmark', 'Hit', 'Miss', 'Hit rate', 'frozen v1 cohort', 'Not matured yet', 'Worst calls', 'too small to interpret']) assert.ok(labels.includes(l), l);
  const text = JSON.stringify(HELP_GUIDES['/track-record']);
  assert.match(text, /Positive = BUY calls did better than SELL calls/);
  assert.match(text, /a SELL that did worse/);
  assert.match(text, /price indices/);
});

test('all generic module cards have individual English guides with explicit limitations', async () => {
  const { MODULE_GUIDES, guideForModule } = await import('../src/lib/help-guides.ts');
  const src = fs.readFileSync(new URL('../src/app/modules.tsx', import.meta.url), 'utf8');
  const detail = fs.readFileSync(new URL('../src/app/module.tsx', import.meta.url), 'utf8');
  const cards = [...src.matchAll(/\{ key: '([^']+)', title: '([^']+)'[^\n]*?\}/g)];
  const generic = cards.filter(m => !m[0].includes('href:'));
  assert.equal(cards.length, 28);
  assert.equal(generic.length, 23);
  assert.deepEqual(Object.keys(MODULE_GUIDES).sort(), generic.map(m => m[1]).sort());
  for (const [, key, title] of generic) {
    const g = guideForModule(key);
    assert.equal(g.title, title);
    assert.ok(g.does && g.sources.length && g.items.length >= 2);
    assert.doesNotMatch(JSON.stringify(g), PERSIAN);
    for (const it of g.items) assert.ok(it.label && it.meaning && it.read);
    assert.ok(detail.includes(title), title);
  }
  assert.match(guideForModule('forecast').does, /not generated/);
  assert.match(guideForModule('crm').does, /descriptive dataset summaries/);
  assert.equal(guideForPath('/how-to').title, 'How to use BIAP Global');
  const overlay = fs.readFileSync(new URL('../src/components/module-help-overlay.tsx', import.meta.url), 'utf8');
  assert.match(overlay, /guideForModule\(params\.key\)/);
  const more = fs.readFileSync(new URL('../src/app/more.tsx', import.meta.url), 'utf8');
  assert.match(more, /About BIAP Global/);
  assert.match(more, /How to use BIAP Global/);
});
