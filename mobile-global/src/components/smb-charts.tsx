import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions, type LayoutChangeEvent } from 'react-native';
import { Fonts } from '@/constants/theme';
import { SmbCard, SmbText, useSmbColors } from '@/components/smb-ui';
import { chartSummary, compact, directionColor, directionWord, formatValue, type BulletSpec, type CardsSpec, type MgmtChart, type Series, type Unit } from '@/lib/smb-charts-data';

type ChartSpec = MgmtChart;

/** Interactive charts drawn with plain React Native views (no native chart library): tap a column or point to read the exact values. */
const H = 170;
const AXIS_W = 40;

/** Width of the plot area. Never wider than the window minus the screen and card padding, so a wrong first measurement (before the card has its final width) cannot push columns out of the card. */
function useWidth() {
  const [w, setW] = useState(0);
  const win = useWindowDimensions().width;
  return [w > 0 ? Math.min(w, win - 56) : 0, (e: LayoutChangeEvent) => setW(Math.round(e.nativeEvent.layout.width))] as const;
}

function Legend({ series }: { series: Series[] }) {
  const c = useSmbColors();
  return <View style={st.legend}>{series.map((s) => <View key={s.name} style={st.legendItem}><View style={[st.dot, { backgroundColor: s.color }]} /><Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>{s.name}</Text></View>)}</View>;
}

/** Bars start at zero; lines are scaled to their own values (with a margin) so small changes stay visible. */
function range(series: Series[], ref: number | undefined, kind: 'bars' | 'line') {
  const vals = series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  if (ref !== undefined) vals.push(ref);
  let lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  if (kind === 'line' && vals.length) {
    const mn = Math.min(...vals), mx = Math.max(...vals), pad = (mx - mn || Math.abs(mx) || 1) * 0.15;
    lo = mn - pad; hi = mx + pad;
    if (mn >= 0 && lo < 0) lo = 0;
  }
  if (hi === lo) hi = lo + 1;
  return { lo, hi };
}

function Readout({ labels, series, index, unit, currency }: { labels: string[]; series: Series[]; index: number | null; unit: Unit; currency?: string }) {
  const c = useSmbColors();
  if (index === null) return <SmbText small secondary>Tap a column to see exact values.</SmbText>;
  return <View style={{ gap: 2 }}>
    <SmbText small bold>{labels[index]}</SmbText>
    {series.map((s) => <View key={s.name} style={st.readRow}><View style={[st.dot, { backgroundColor: s.color }]} /><Text style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flexShrink: 1 }}>{s.name}: <Text style={{ fontWeight: '800' }}>{s.values[index] === null || s.values[index] === undefined ? 'No data' : formatValue(s.values[index], unit, currency)}</Text></Text></View>)}
  </View>;
}

function Plot({ spec }: { spec: Extract<ChartSpec, { kind: 'bars' | 'line' }> }) {
  const c = useSmbColors();
  const [w, onLayout] = useWidth();
  const [sel, setSel] = useState<number | null>(null);
  const { lo, hi } = range(spec.series, spec.refLine?.value, spec.kind);
  const TOP = 10;
  const y = (v: number) => TOP + ((hi - v) / (hi - lo)) * (H - TOP);
  const plotW = Math.max(0, w - AXIS_W);
  const n = Math.max(1, spec.labels.length);
  const gw = plotW / n;
  const bw = Math.max(4, Math.min(30, (gw - 8) / spec.series.length));
  const cx = (i: number) => AXIS_W + gw * i + gw / 2;
  const every = Math.ceil(n / Math.max(1, Math.floor(plotW / 54)));
  return <View>
    <View onLayout={onLayout} style={{ height: H + 24, overflow: 'hidden' }}>
      {w > 0 ? <>
        <Text style={[st.axis, { top: TOP - 7, color: c.textSecondary }]}>{compact(hi)}{spec.unit === 'pct' ? ' %' : ''}</Text>
        <Text style={[st.axis, { top: H - 7, color: c.textSecondary }]}>{compact(lo)}{spec.unit === 'pct' ? ' %' : ''}</Text>
        {lo <= 0 && hi >= 0 ? <View style={[st.grid, { top: y(0), left: AXIS_W, width: plotW, backgroundColor: c.textSecondary }]} /> : null}
        {spec.refLine ? <><View style={[st.grid, { top: y(spec.refLine.value), left: AXIS_W, width: plotW, backgroundColor: '#d97706', opacity: 0.9 }]} /><Text style={[st.refLabel, { top: y(spec.refLine.value) - 13, right: 0 }]}>{spec.refLine.label}</Text></> : null}
        {spec.kind === 'bars' ? spec.labels.map((_, i) => spec.series.map((s, k) => {
          const v = s.values[i]; if (v === null) return null;
          const x = AXIS_W + gw * i + (gw - bw * spec.series.length) / 2 + bw * k;
          const top = y(Math.max(v, 0)), h = Math.max(2, Math.abs(y(v) - y(0)));
          return <View key={`${i}-${k}`} style={{ position: 'absolute', left: x, top, width: bw - 2, height: h, backgroundColor: s.color, opacity: sel === null || sel === i ? 1 : 0.4, borderRadius: 2 }} />;
        })) : spec.series.map((s, k) => {
          const pts = s.values.map((v, i) => (v === null ? null : { x: cx(i), y: y(v) }));
          return <View key={k} style={StyleSheet.absoluteFill} pointerEvents="none">
            {pts.map((p, i) => { const q = pts[i + 1]; if (!p || !q) return null; const len = Math.hypot(q.x - p.x, q.y - p.y); const ang = Math.atan2(q.y - p.y, q.x - p.x);
              return <View key={`l${i}`} style={{ position: 'absolute', left: (p.x + q.x) / 2 - len / 2, top: (p.y + q.y) / 2 - 1, width: len, height: 2.5, backgroundColor: s.color, transform: [{ rotate: `${ang}rad` }] }} />; })}
            {pts.map((p, i) => (p ? <View key={`p${i}`} style={{ position: 'absolute', left: p.x - (sel === i ? 6 : 4), top: p.y - (sel === i ? 6 : 4), width: sel === i ? 12 : 8, height: sel === i ? 12 : 8, borderRadius: 6, backgroundColor: s.color, borderWidth: 1.5, borderColor: c.background }} /> : null))}
          </View>;
        })}
        {spec.labels.map((l, i) => (i % every === 0 ? <Text key={`t${i}`} numberOfLines={1} style={[st.xlabel, { left: AXIS_W + gw * i, width: gw * every, color: c.textSecondary }]}>{l}</Text> : null))}
        {spec.labels.map((l, i) => <Pressable key={`h${i}`} accessibilityRole="button" accessibilityLabel={`${l}: ${spec.series.map((s) => `${s.name} ${formatValue(s.values[i], spec.unit, spec.currency)}`).join(', ')}`}
          onPress={() => setSel(sel === i ? null : i)} style={{ position: 'absolute', left: AXIS_W + gw * i, width: gw, top: 0, height: H + 20 }} />)}
      </> : null}
    </View>
    {spec.series.length > 1 || spec.kind === 'line' ? <Legend series={spec.series} /> : null}
    <Readout labels={spec.labels} series={spec.series} index={sel} unit={spec.unit} currency={spec.currency} />
  </View>;
}

function HBars({ spec }: { spec: Extract<ChartSpec, { kind: 'hbars' }> }) {
  const c = useSmbColors();
  const vals = spec.values.filter((v): v is number => v !== null);
  const max = Math.max(1e-9, ...vals.map((v) => Math.abs(v)), spec.ref ? Math.abs(spec.ref.value) : 0);
  const [sel, setSel] = useState<number | null>(null);
  return <View style={{ gap: 7 }}>
    {spec.ref ? <Text style={{ color: '#d97706', fontFamily: Fonts.sans, fontSize: 10.5, fontWeight: '700' }}>| {spec.ref.label}</Text> : null}
    {spec.labels.map((l, i) => { const v = spec.values[i]; const frac = v === null ? 0 : Math.abs(v) / max;
      return <Pressable key={l + i} onPress={() => setSel(sel === i ? null : i)} accessibilityLabel={`${l}: ${v === null ? 'no data' : formatValue(v, spec.unit, spec.currency)}`} style={{ gap: 3, minHeight: 36 }}>
        <View style={st.hRow}>
          <Text numberOfLines={2} style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flex: 1 }}>{l}</Text>
          <Text style={{ color: v === null ? c.textSecondary : c.text, fontFamily: Fonts.sans, fontSize: 11.5, fontWeight: '800', flexShrink: 0 }}>{v === null ? 'No data' : formatValue(v, spec.unit, spec.currency, false)}</Text>
        </View>
        <View style={[st.track, { backgroundColor: c.backgroundSelected }]}>{v === null ? null : <View style={{ width: `${Math.max(2, frac * 100)}%`, height: 9, borderRadius: 5, backgroundColor: spec.colors?.[i] || (v !== null && v < 0 ? '#dc2626' : '#2563eb') }} />}{spec.ref ? <View style={{ position: 'absolute', left: `${(Math.abs(spec.ref.value) / max) * 100}%`, top: 0, width: 2, height: 9, backgroundColor: '#d97706' }} /> : null}</View>
      </Pressable>; })}
  </View>;
}

function Gauge({ spec }: { spec: Extract<ChartSpec, { kind: 'gauge' }> }) {
  const c = useSmbColors();
  const span = spec.max - spec.min;
  const pos = Math.min(1, Math.max(0, (spec.value - spec.min) / span));
  return <View style={{ gap: 6 }}>
    <View style={{ height: 34, justifyContent: 'center' }}>
      <View style={{ flexDirection: 'row', height: 14, borderRadius: 7, overflow: 'hidden' }}>{spec.zones.map((z) => <View key={z.label} style={{ flex: (z.to - z.from) / span, backgroundColor: z.color }} />)}</View>
      <View style={{ position: 'absolute', left: `${pos * 100}%`, marginLeft: -2, top: 0, width: 4, height: 34, backgroundColor: c.text, borderRadius: 2 }} />
    </View>
    <View style={{ flexDirection: 'row' }}>{spec.zones.map((z) => <Text key={z.label} style={{ flex: (z.to - z.from) / span, color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 10, textAlign: 'center' }} numberOfLines={1}>{z.label}</Text>)}</View>
    <SmbText bold>{spec.caption}</SmbText>
  </View>;
}

const HEAT_CELL = 44;
/** Cohort triangle: colour intensity = retention share, the exact % is printed in every observed cell, empty = not observed yet. Scrolls sideways inside the card when there are many columns. */
function Heat({ spec }: { spec: Extract<ChartSpec, { kind: 'heat' }> }) {
  const c = useSmbColors();
  const [w, onLayout] = useWidth();
  const label = 96;
  const fit = w > 0 ? Math.floor((w - label) / spec.colLabels.length) : HEAT_CELL;
  const cell = Math.max(fit >= HEAT_CELL ? fit : HEAT_CELL, HEAT_CELL);
  const grid = <View style={{ gap: 3 }}>
    <View style={st.hRow}><View style={{ width: label }} />{spec.colLabels.map((l) => <Text key={l} style={[st.cell, { width: cell - 3, flex: 0, color: c.textSecondary }]}>{l}</Text>)}</View>
    {spec.rowLabels.map((rl, r) => <View key={rl} style={st.hRow}>
      <Text numberOfLines={2} style={{ width: label, color: c.text, fontFamily: Fonts.sans, fontSize: 10.5 }}>{rl}</Text>
      {spec.colLabels.map((_, k) => { const v = spec.values[r][k]; return <View key={k} accessibilityLabel={`${rl}, ${spec.colLabels[k]}: ${v === null ? 'not observed' : `${formatValue(v, 'pct')}`}`} style={[st.cellBox, { width: cell - 3, flex: 0, backgroundColor: v === null ? c.backgroundSelected : `rgba(37,99,235,${0.12 + 0.88 * Math.min(1, Math.max(0, v) / 100)})` }]}><Text style={{ color: v !== null && v > 55 ? '#fff' : c.text, fontSize: 10, fontFamily: Fonts.sans, fontWeight: '700' }}>{v === null ? '–' : `${Math.round(v)}%`}</Text></View>; })}
    </View>)}
    <View style={[st.hRow, { marginTop: 4 }]}><Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 9.5 }}>Low</Text>
      {[0, 25, 50, 75, 100].map((p) => <View key={p} style={{ width: 22, height: 8, borderRadius: 2, backgroundColor: `rgba(37,99,235,${0.12 + 0.88 * (p / 100)})` }} />)}
      <Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 9.5 }}>High retention</Text></View>
  </View>;
  return <View onLayout={onLayout}><ScrollView horizontal showsHorizontalScrollIndicator={fit < HEAT_CELL}>{grid}</ScrollView></View>;
}

function Funnel({ spec }: { spec: Extract<ChartSpec, { kind: 'funnel' }> }) {
  const c = useSmbColors();
  const max = Math.max(1, ...spec.values);
  return <View style={{ gap: 6 }}>{spec.labels.map((l, i) => <View key={l} style={{ gap: 2 }}>
    <View style={st.hRow}><Text numberOfLines={2} style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flex: 1 }}>{l}</Text><Text style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, fontWeight: '800' }}>{spec.missing?.[i] ? 'No data' : formatValue(spec.values[i], 'num')}</Text></View>
    <View style={{ alignItems: 'center' }}>{spec.missing?.[i] ? null : <View style={{ width: `${Math.max(6, (spec.values[i] / max) * 100)}%`, height: 16, borderRadius: 4, backgroundColor: '#2563eb', opacity: 1 - i * 0.12 }} />}</View>
    <SmbText small secondary>{spec.notes[i]}</SmbText>
  </View>)}</View>;
}

function Cards({ spec }: { spec: CardsSpec }) {
  const c = useSmbColors();
  return <View style={st.cardWrap}>{spec.cards.map((k, i) => {
    const col = k.direction ? directionColor(k.direction) : c.text;
    const icon = k.direction === 'better' ? '✓ ' : k.direction === 'worse' ? '! ' : '';
    const arrow = k.changePct === null || k.changePct === undefined ? '' : k.changePct > 0 ? '▲ ' : k.changePct < 0 ? '▼ ' : '';
    return <View key={i} accessible accessibilityLabel={k.text} style={[st.kcard, { borderColor: k.direction ? directionColor(k.direction) : c.backgroundSelected, backgroundColor: c.background }]}>
      <Text numberOfLines={2} style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>{k.label}</Text>
      {k.value === null ? <Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 12 }}>{k.text && k.text !== `${k.label}: —` ? k.text.replace(`${k.label}: `, '') : 'No data'}</Text>
        : <Text adjustsFontSizeToFit numberOfLines={1} style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 19, fontWeight: '900' }}>{formatValue(k.value, k.unit, k.currency)}</Text>}
      {k.period ? <Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 10 }}>{k.period}</Text> : null}
      {k.previous ? <Text style={{ color: col, fontFamily: Fonts.sans, fontSize: 10.5, fontWeight: '700' }}>{icon}{arrow}{k.changePct === null || k.changePct === undefined ? '' : `${k.changePct > 0 ? '+' : ''}${formatValue(k.changePct, 'pct')} `}vs {formatValue(k.previous.value, k.unit, k.currency, true)}{k.previous.period ? ` (${k.previous.period})` : ''} · {directionWord(k.direction)}</Text> : null}
    </View>; })}</View>;
}

const STATUS: Record<string, { color: string; word: string; icon: string }> = { on_track: { color: '#16a34a', word: 'On track', icon: '✓' }, at_risk: { color: '#d97706', word: 'At risk', icon: '!' }, off_track: { color: '#dc2626', word: 'Off track', icon: '✕' }, unknown: { color: '#94a3b8', word: 'No status', icon: '?' } };
function Bullet({ spec }: { spec: BulletSpec }) {
  const c = useSmbColors();
  return <View style={{ gap: 10 }}>{spec.items.map((b, i) => {
    const max = Math.max(1e-9, Math.abs(b.actual ?? 0), Math.abs(b.target ?? 0)) * 1.1; const s = STATUS[b.status] || STATUS.unknown;
    return <View key={i} style={{ gap: 3 }} accessible accessibilityLabel={`${b.label}: actual ${formatValue(b.actual, b.unit, b.currency)}, target ${formatValue(b.target, b.unit, b.currency)}, ${s.word}`}>
      <View style={st.hRow}><Text numberOfLines={2} style={{ flex: 1, color: c.text, fontFamily: Fonts.sans, fontSize: 11.5 }}>{b.label}{b.period ? ` (${b.period})` : ''}</Text><Text style={{ color: s.color, fontFamily: Fonts.sans, fontSize: 11, fontWeight: '800' }}>{s.icon} {s.word}</Text></View>
      <View style={[st.track, { height: 14, backgroundColor: c.backgroundSelected }]}>
        {b.actual === null ? null : <View style={{ width: `${Math.max(2, (Math.abs(b.actual) / max) * 100)}%`, height: 14, backgroundColor: s.color, borderRadius: 5 }} />}
        {b.target === null ? null : <View style={{ position: 'absolute', left: `${(Math.abs(b.target) / max) * 100}%`, top: 0, width: 3, height: 14, backgroundColor: c.text }} />}
      </View>
      <Text style={{ color: c.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>Actual <Text style={{ color: c.text, fontWeight: '800' }}>{b.actual === null ? 'no data' : formatValue(b.actual, b.unit, b.currency)}</Text> · Target <Text style={{ color: c.text, fontWeight: '800' }}>{b.target === null ? 'no data' : formatValue(b.target, b.unit, b.currency)}</Text>{b.lowerBetter ? ' · lower is better' : ''}</Text>
    </View>; })}</View>;
}

const noteOf = (s: ChartSpec): string | undefined => ((s as { note?: string }).note);

export function SmbChart({ spec }: { spec: MgmtChart }) {
  return <SmbCard>
    <View accessible accessibilityLabel={chartSummary(spec)}><SmbText bold>{spec.title}</SmbText></View>
    {spec.kind === 'bars' || spec.kind === 'line' ? <Plot spec={spec} /> : spec.kind === 'hbars' ? <HBars spec={spec} /> : spec.kind === 'gauge' ? <Gauge spec={spec} /> : spec.kind === 'heat' ? <Heat spec={spec} /> : spec.kind === 'cards' ? <Cards spec={spec} /> : spec.kind === 'bullet' ? <Bullet spec={spec} /> : <Funnel spec={spec} />}
    {noteOf(spec) ? <SmbText small secondary>{noteOf(spec)}</SmbText> : null}
  </SmbCard>;
}

const st = StyleSheet.create({
  legend: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 4 }, legendItem: { flexDirection: 'row', alignItems: 'center', gap: 5 }, dot: { width: 9, height: 9, borderRadius: 5 },
  axis: { position: 'absolute', left: 0, width: AXIS_W - 4, fontSize: 9.5, textAlign: 'right', fontFamily: Fonts.sans },
  grid: { position: 'absolute', height: StyleSheet.hairlineWidth * 2, opacity: 0.45 },
  refLabel: { position: 'absolute', fontSize: 9.5, color: '#d97706', fontFamily: Fonts.sans, fontWeight: '700' },
  xlabel: { position: 'absolute', top: H + 6, fontSize: 9.5, textAlign: 'center', fontFamily: Fonts.sans },
  readRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  hRow: { flexDirection: 'row', alignItems: 'center', gap: 8 }, track: { height: 9, borderRadius: 5, overflow: 'hidden' },
  cardWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 }, kcard: { flexGrow: 1, flexBasis: 140, minWidth: 130, maxWidth: '100%', borderWidth: 1, borderRadius: 10, padding: 9, gap: 2 },
  cell: { flex: 1, textAlign: 'center', fontSize: 10, fontFamily: Fonts.sans }, cellBox: { flex: 1, height: 26, alignItems: 'center', justifyContent: 'center', borderRadius: 4 },
});
