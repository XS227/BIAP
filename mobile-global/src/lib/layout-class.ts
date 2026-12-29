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

/** Text-size multiplier by window class. Phones keep their design sizes (1); larger windows read a little bigger. */
export function fontScale(cls: LayoutClass): number {
  return cls === 'compact' ? 1 : cls === 'medium' ? 1.1 : 1.2;
}

type StyleMap = Record<string, Record<string, unknown>>;

/**
 * Copy of a style map with fontSize and lineHeight scaled for the window class. Nothing else changes, so spacing, colours and the
 * compact (phone) layout stay exactly as designed. Sizes are rounded to the nearest half point.
 */
export function responsiveStyles<T extends StyleMap>(base: T, cls: LayoutClass): T {
  const k = fontScale(cls);
  if (k === 1) return base;
  const half = (v: number) => Math.round(v * k * 2) / 2;
  const out: StyleMap = {};
  for (const [name, style] of Object.entries(base)) {
    const next: Record<string, unknown> = { ...style };
    if (typeof next.fontSize === 'number') next.fontSize = half(next.fontSize);
    if (typeof next.lineHeight === 'number') next.lineHeight = half(next.lineHeight);
    out[name] = next;
  }
  return out as T;
}
