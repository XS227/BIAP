import test from 'node:test';
import assert from 'node:assert/strict';
const { HELP_GUIDES, HELP_SECTIONS, bilingualGuide, AI_ANALYSIS_SERVER_ROUTE_AVAILABLE } = await import('../src/lib/help-guides.ts');
const fs = await import('node:fs');

const NEEDED = ['/track-record', '/audit', '/broker', '/credit-lab', '/favorites', '/profile', '/more', '/ai-analysis', '/stock/'];
const PERSIAN = /[\u0600-\u06FF]/;

test('every screen without a guide now has one, in English and Persian', () => {
  for (const key of NEEDED) {
    for (const lang of ['en', 'fa']) {
      const g = HELP_GUIDES[key]?.[lang];
      assert.ok(g, `${key} ${lang}`);
      assert.ok(g.title && g.purpose && g.steps.length >= 3 && g.checks.length >= 1 && g.caution, `${key} ${lang} incomplete`);
      assert.equal(PERSIAN.test(g.purpose), lang === 'fa', `${key} ${lang} language mix`);
      assert.equal(PERSIAN.test(g.caution), lang === 'fa', `${key} ${lang} caution language`);
    }
    if (key !== '/profile') assert.match(HELP_GUIDES[key].en.caution, /not investment advice|never receives/, key);   // the profile screen has no investment content
  }
  assert.equal(bilingualGuide('/stock/AAPL', 'en').title, 'Stock analysis');
  assert.equal(bilingualGuide('/market', 'en'), null);          // screens that already have an English guide keep it
  assert.ok(HELP_SECTIONS.fa.purpose && HELP_SECTIONS.fa.important);
});

test('the stock guide explains Risk, Performance and the live / official labels', () => {
  const en = JSON.stringify(HELP_GUIDES['/stock/'].en), fa = JSON.stringify(HELP_GUIDES['/stock/'].fa);
  for (const w of ['Risk Agent', 'Performance Agent', 'official scan', 'live']) assert.ok(en.includes(w), w);
  for (const w of ['عامل ریسک', 'عامل عملکرد', 'اسکن رسمی', 'زنده']) assert.ok(fa.includes(w), w);
});

test('AI Company Analysis stays hidden in More until the server route exists', () => {
  assert.equal(AI_ANALYSIS_SERVER_ROUTE_AVAILABLE, false);
  const more = fs.readFileSync(new URL('../src/app/more.tsx', import.meta.url), 'utf8');
  assert.match(more, /AI_ANALYSIS_SERVER_ROUTE_AVAILABLE\?\[/);
});
