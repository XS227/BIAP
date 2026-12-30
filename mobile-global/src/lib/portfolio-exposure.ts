// Exposure summary of a proposed portfolio, computed only from the allocations the server returned (weights, country, currency) and the
// sector the analysis carries. A stock without a sector is "Unclassified", never guessed. Nothing here changes the proposal.
export type ExposureAllocation = { ticker?: string; country?: string; currency?: string; weight_pct?: number; sector?: string | null };
export type ExposureRow = { label: string; weightPct: number };
export type Exposure = {
  invested: number; cash: number; positions: number; largest: { ticker: string; weightPct: number } | null; effectivePositions: number | null;
  byCountry: ExposureRow[]; byCurrency: ExposureRow[]; bySector: ExposureRow[]; unclassifiedPct: number; warnings: string[];
};

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

function group(items: ExposureAllocation[], key: (a: ExposureAllocation) => string | null | undefined, fallback: string): ExposureRow[] {
  const sums = new Map<string, number>();
  for (const a of items) sums.set((key(a) || '').trim() || fallback, (sums.get((key(a) || '').trim() || fallback) ?? 0) + (a.weight_pct as number));
  return [...sums.entries()].map(([label, weightPct]) => ({ label, weightPct })).sort((x, y) => y.weightPct - x.weightPct || x.label.localeCompare(y.label));
}

/** The limits the profile sent to the Portfolio Agent. Each is optional: a missing limit means no check, never a guessed one. */
export type ExposureLimits = { maxPositionPct?: number | null; maxCountryPct?: number | null; maxSectorPct?: number | null };

/** A breach is reported, never corrected here (the server enforces the limits when it builds the proposal). Currency has no limit in the profile. */
export function portfolioExposure(allocations: ExposureAllocation[] | undefined, cashPct: number | null | undefined, limits: ExposureLimits = {}): Exposure | null {
  const { maxPositionPct = null, maxCountryPct = null, maxSectorPct = null } = limits;
  const items = (allocations || []).filter((a) => finite(a.weight_pct) && (a.weight_pct as number) > 0);
  if (!items.length) return null;
  const invested = items.reduce((s, a) => s + (a.weight_pct as number), 0);
  const largestItem = items.reduce((m, a) => ((a.weight_pct as number) > (m.weight_pct as number) ? a : m), items[0]);
  const shares = items.map((a) => (a.weight_pct as number) / invested);
  const hhi = shares.reduce((s, x) => s + x * x, 0);
  const bySector = group(items, (a) => a.sector, 'Unclassified');
  const exposure: Exposure = {
    invested, cash: finite(cashPct) ? cashPct : Math.max(0, 100 - invested), positions: items.length,
    largest: { ticker: largestItem.ticker || '?', weightPct: largestItem.weight_pct as number }, effectivePositions: hhi > 0 ? 1 / hhi : null,
    byCountry: group(items, (a) => a.country, 'Unknown'), byCurrency: group(items, (a) => a.currency, 'Unknown'), bySector,
    unclassifiedPct: bySector.find((r) => r.label === 'Unclassified')?.weightPct ?? 0, warnings: [],
  };
  if (finite(maxPositionPct) && exposure.largest && exposure.largest.weightPct > maxPositionPct + 1e-9) exposure.warnings.push(`${exposure.largest.ticker} is ${exposure.largest.weightPct.toFixed(1)}%, above the ${maxPositionPct}% position limit.`);
  for (const [name, rows, cap] of [['country', exposure.byCountry.filter((r) => r.label !== 'Unknown'), maxCountryPct], ['sector', exposure.bySector.filter((r) => r.label !== 'Unclassified'), maxSectorPct]] as const) {
    const top = rows[0];
    if (finite(cap) && top && top.weightPct > cap + 1e-9) exposure.warnings.push(`${top.label} is ${top.weightPct.toFixed(1)}% of the portfolio by ${name}, above the ${cap}% ${name} limit.`);
  }
  if (exposure.unclassifiedPct > 0) exposure.warnings.push(`${exposure.unclassifiedPct.toFixed(1)}% has no sector classification, so sector concentration is understated.`);
  return exposure;
}

export function exposureLines(e: Exposure | null): string[] {
  if (!e) return [];
  const row = (rows: ExposureRow[]) => rows.map((r) => `${r.label} ${r.weightPct.toFixed(1)}%`).join(' • ');
  return [
    `Invested ${e.invested.toFixed(1)}% • Cash ${e.cash.toFixed(1)}% • ${e.positions} position${e.positions === 1 ? '' : 's'}${e.effectivePositions != null ? ` (about ${e.effectivePositions.toFixed(1)} equally-sized positions of diversification)` : ''}`,
    `Largest position: ${e.largest?.ticker} ${e.largest?.weightPct.toFixed(1)}%`,
    `By country: ${row(e.byCountry)}`, `By currency: ${row(e.byCurrency)}`, `By sector: ${row(e.bySector)}`, ...e.warnings,
  ];
}
