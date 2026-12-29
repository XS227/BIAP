import test from 'node:test';
import assert from 'node:assert/strict';
const { layoutClass, contentMaxWidth, dataFontSize, chartBasis } = await import('../src/lib/layout-class.ts');

test('window classes match phones, foldables and tablets', () => {
  assert.equal(layoutClass(360), 'compact'); assert.equal(layoutClass(599.9), 'compact');   // phone, folded cover screen
  assert.equal(layoutClass(600), 'medium'); assert.equal(layoutClass(720), 'medium');        // small tablet, many unfolded foldables
  assert.equal(layoutClass(840), 'expanded'); assert.equal(layoutClass(1280), 'expanded');   // tablet, desktop window
  assert.equal(layoutClass(Number.NaN), 'compact'); assert.equal(layoutClass(0), 'compact');
});

test('content width, font size and chart tiles follow the class and stay readable', () => {
  assert.equal(contentMaxWidth('compact'), 800); assert.equal(contentMaxWidth('medium'), 800); assert.equal(contentMaxWidth('expanded'), 1040);
  assert.deepEqual(['compact', 'medium', 'expanded'].map(dataFontSize), [12, 13, 14]);
  assert.ok(['compact', 'medium', 'expanded'].every((c) => dataFontSize(c) >= 12));
  assert.equal(chartBasis(340), 340 < 280 ? 280 : 340); assert.equal(chartBasis(800), 395); assert.equal(chartBasis(1040), 340);
  for (const w of [200, 280, 360, 600, 800, 1040, 1600]) assert.ok(chartBasis(w) >= 280);
});
