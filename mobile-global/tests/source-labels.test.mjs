import test from 'node:test';
import assert from 'node:assert/strict';
const { sourceTag, sortKeyNote, nearCandidateLabel, liveAnalysisLabel, liveMayDiffer, scoreScanSuffix } = await import('../src/lib/scan-display.ts');

const PERSIAN = /[\u0600-\u06FF]/;
const LATIN_WORD = /[A-Za-z]{3,}/;

test('live fields say live, stored fields carry the scan time', () => {
  const a = { fieldSources: { score: 'stored', overallCalibratedConfidence: 'live' }, official: { analyzedAt: '2026-12-04T21:48:04+00:00' } };
  assert.equal(sourceTag(a, 'overallCalibratedConfidence'), ' · live');
  assert.equal(sourceTag(a, 'score'), ' · official scan 2026-12-04 21:48 UTC');
  assert.match(sourceTag(a, 'overallCalibratedConfidence', 'fa'), /زنده/);
  assert.match(sourceTag(a, 'score', 'fa'), /اسکن رسمی/);
});

test('older servers (no fieldSources) get no label and nothing breaks', () => {
  assert.equal(sourceTag({}, 'score'), '');
  assert.equal(sourceTag(undefined, 'score', 'fa'), '');
  assert.equal(sourceTag({ fieldSources: { score: 'stored' } }, 'score'), ' · official scan');
});

test('the four list/stock labels show ONLY the selected language, never both', () => {
  for (const f of [sortKeyNote, nearCandidateLabel, liveAnalysisLabel, liveMayDiffer]) {
    const en = f('en'), fa = f('fa');
    assert.doesNotMatch(en, PERSIAN, `English text has Persian: ${en}`);
    assert.match(fa, PERSIAN);
    assert.doesNotMatch(fa.replace(/ACCUMULATE|BUY|×/g, ''), LATIN_WORD, `Persian text has English words: ${fa}`);
    assert.doesNotMatch(en, /·/, 'no bilingual separator');
  }
  assert.match(sortKeyNote('en'), /stored scan score × confidence/);
  assert.match(nearCandidateLabel('en'), /ranking, not a forecast/);
  assert.match(scoreScanSuffix('2026-12-04T21:48:00Z', 'fa'), /اسکن/);
});
