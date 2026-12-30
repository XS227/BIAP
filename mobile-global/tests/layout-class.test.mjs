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

test('responsiveStyles: phones unchanged, larger windows scale only text sizes, input never mutated', async () => {
  const { responsiveStyles, fontScale } = await import('../src/lib/layout-class.ts');
  const base = { a: { fontSize: 9, lineHeight: 15, padding: 12, color: '#000' }, b: { margin: 4 }, c: { fontSize: 10.5 } };
  const snapshot = JSON.stringify(base);
  assert.equal(responsiveStyles(base, 'compact'), base, 'compact returns the very same object');
  const m = responsiveStyles(base, 'medium');
  assert.equal(m.a.fontSize, 10); assert.equal(m.a.lineHeight, 16.5); assert.equal(m.a.padding, 12); assert.equal(m.a.color, '#000');
  assert.deepEqual(m.b, { margin: 4 }); assert.equal(m.c.fontSize, 11.5);
  const x = responsiveStyles(base, 'expanded');
  assert.equal(x.a.fontSize, 11); assert.ok(fontScale('expanded') > fontScale('medium') && fontScale('medium') > fontScale('compact'));
  assert.equal(JSON.stringify(base), snapshot);
});
