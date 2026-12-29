import { useState } from 'react';
import { Pressable, StyleSheet, Text, View, useWindowDimensions, type LayoutChangeEvent } from 'react-native';
import { Fonts } from '@/constants/theme';
import { SmbCard, SmbText, useSmbColors } from '@/components/smb-ui';
import { compact, formatValue, type ChartSpec, type Series, type Unit } from '@/lib/smb-charts-data';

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
    {series.map((s) => <View key={s.name} style={st.readRow}><View style={[st.dot, { backgroundColor: s.color }]} /><Text style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flexShrink: 1 }}>{s.name}: <Text style={{ fontWeight: '800' }}>{formatValue(s.values[index], unit, currency)}</Text></Text></View>)}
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
      return <Pressable key={l + i} onPress={() => setSel(sel === i ? null : i)} accessibilityLabel={`${l}: ${formatValue(v, spec.unit, spec.currency)}`} style={{ gap: 3 }}>
        <View style={st.hRow}>
          <Text numberOfLines={2} style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flex: 1 }}>{l}</Text>
          <Text style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, fontWeight: '800', flexShrink: 0 }}>{formatValue(v, spec.unit, spec.currency, sel !== i)}</Text>
        </View>
        <View style={[st.track, { backgroundColor: c.backgroundSelected }]}><View style={{ width: `${Math.max(2, frac * 100)}%`, height: 9, borderRadius: 5, backgroundColor: spec.colors?.[i] || (v !== null && v < 0 ? '#dc2626' : '#2563eb') }} />{spec.ref ? <View style={{ position: 'absolute', left: `${(Math.abs(spec.ref.value) / max) * 100}%`, top: 0, width: 2, height: 9, backgroundColor: '#d97706' }} /> : null}</View>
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

function Heat({ spec }: { spec: Extract<ChartSpec, { kind: 'heat' }> }) {
  const c = useSmbColors();
  return <View style={{ gap: 3 }}>
    <View style={st.hRow}><View style={{ width: 92 }} />{spec.colLabels.map((l) => <Text key={l} style={[st.cell, { color: c.textSecondary }]}>{l}</Text>)}</View>
    {spec.rowLabels.map((rl, r) => <View key={rl} style={st.hRow}>
      <Text numberOfLines={1} style={{ width: 92, color: c.text, fontFamily: Fonts.sans, fontSize: 10.5 }}>{rl}</Text>
      {spec.colLabels.map((_, k) => { const v = spec.values[r][k]; return <View key={k} style={[st.cellBox, { backgroundColor: v === null ? c.backgroundSelected : `rgba(37,99,235,${0.12 + 0.88 * Math.min(1, v / 100)})` }]}><Text style={{ color: v !== null && v > 55 ? '#fff' : c.text, fontSize: 10, fontFamily: Fonts.sans, fontWeight: '700' }}>{v === null ? '' : `${Math.round(v)}`}</Text></View>; })}
    </View>)}
  </View>;
}

function Funnel({ spec }: { spec: Extract<ChartSpec, { kind: 'funnel' }> }) {
  const c = useSmbColors();
  const max = Math.max(1, ...spec.values);
  return <View style={{ gap: 6 }}>{spec.labels.map((l, i) => <View key={l} style={{ gap: 2 }}>
    <View style={st.hRow}><Text numberOfLines={2} style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, flex: 1 }}>{l}</Text><Text style={{ color: c.text, fontFamily: Fonts.sans, fontSize: 11.5, fontWeight: '800' }}>{formatValue(spec.values[i], 'num')}</Text></View>
    <View style={{ alignItems: 'center' }}><View style={{ width: `${Math.max(6, (spec.values[i] / max) * 100)}%`, height: 16, borderRadius: 4, backgroundColor: '#2563eb', opacity: 1 - i * 0.12 }} /></View>
    <SmbText small secondary>{spec.notes[i]}</SmbText>
  </View>)}</View>;
}

const noteOf = (s: ChartSpec): string | undefined => ((s as { note?: string }).note);

export function SmbChart({ spec }: { spec: ChartSpec }) {
  return <SmbCard>
    <SmbText bold>{spec.title}</SmbText>
    {spec.kind === 'bars' || spec.kind === 'line' ? <Plot spec={spec} /> : spec.kind === 'hbars' ? <HBars spec={spec} /> : spec.kind === 'gauge' ? <Gauge spec={spec} /> : spec.kind === 'heat' ? <Heat spec={spec} /> : <Funnel spec={spec} />}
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
  cell: { flex: 1, textAlign: 'center', fontSize: 10, fontFamily: Fonts.sans }, cellBox: { flex: 1, height: 26, alignItems: 'center', justifyContent: 'center', borderRadius: 4 },
});
