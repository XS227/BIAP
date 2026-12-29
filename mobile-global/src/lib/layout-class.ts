// Window-width classes for phones, tablets and foldables (both the cover and the unfolded screen). The width is read live, so folding or
// rotating re-lays the screen out. Thresholds follow the Android window-size classes (compact < 600, medium < 840, expanded >= 840 dp).
export type LayoutClass = 'compact' | 'medium' | 'expanded';

export function layoutClass(width: number): LayoutClass {
  if (!Number.isFinite(width) || width < 600) return 'compact';
  return width < 840 ? 'medium' : 'expanded';
}

/** Reading column width: unchanged 800 on phones and medium windows, wider on expanded windows so tablets are not a narrow strip. */
export function contentMaxWidth(cls: LayoutClass, base = 800): number {
  return cls === 'expanded' ? Math.round(base * 1.3) : base;
}

/** Small data rows grow a little on larger windows; never below 12 so numbers stay readable. */
export function dataFontSize(cls: LayoutClass): number {
  return cls === 'compact' ? 12 : cls === 'medium' ? 13 : 14;
}

/** Width of one chart tile: one column on compact, two on medium, up to three on expanded, never narrower than 280. */
export function chartBasis(contentWidth: number): number {
  const columns = contentWidth >= 960 ? 3 : contentWidth >= 600 ? 2 : 1;
  return Math.max(280, Math.floor((contentWidth - 10 * (columns - 1)) / columns));
}
