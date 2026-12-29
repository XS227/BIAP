import test from 'node:test';
import assert from 'node:assert/strict';
const { sourceTag, SORT_KEY_NOTE, NEAR_CANDIDATE_LABEL, LIVE_ANALYSIS_LABEL, LIVE_MAY_DIFFER } = await import('../src/lib/scan-display.ts');

test('live fields say live, stored fields carry the scan time', () => {
  const a = { fieldSources: { score: 'stored', overallCalibratedConfidence: 'live' }, official: { analyzedAt: '2026-12-04T21:48:04+00:00' } };
  assert.equal(sourceTag(a, 'overallCalibratedConfidence'), ' · live');
  assert.equal(sourceTag(a, 'score'), ' · official scan 2026-12-04 21:48 UTC');
});

test('older servers (no fieldSources) get no label', () => {
  assert.equal(sourceTag({}, 'score'), '');
  assert.equal(sourceTag(undefined, 'score'), '');
});

test('the four labels are English only (owner 2026-12-05) and the near list is a ranking, not a forecast', () => {
  for (const t of [SORT_KEY_NOTE, NEAR_CANDIDATE_LABEL, LIVE_ANALYSIS_LABEL, LIVE_MAY_DIFFER]) assert.doesNotMatch(t, /[؀-ۿ]/, t);
  assert.match(SORT_KEY_NOTE, /stored scan score × confidence/);
  assert.match(NEAR_CANDIDATE_LABEL, /ranking, not a forecast/);
});
