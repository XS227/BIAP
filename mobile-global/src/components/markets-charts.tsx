import { useCallback, useEffect, useState } from 'react';
import type { LayoutChangeEvent } from 'react-native';
import { Pressable, StyleSheet, Text, View, useWindowDimensions } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Brand, Fonts, Radius, Spacing } from '@/constants/theme';
import { chartBasis, contentMaxWidth, layoutClass } from '@/lib/layout-class';
import { DISPLAY_MODES, type ChartSpec, type DisplayMode, type PriceChartModel } from '@/lib/markets-charts-data';

const KEY = 'biap:markets:display-mode:v1';
const LABEL: Record<DisplayMode, string> = { table: 'Table', charts: 'Charts', both: 'Both' };

/** Table / Charts / Both, remembered on the device. Default is Both so nothing disappears for existing users. */
export function useDisplayMode(): [DisplayMode, (m: DisplayMode) => void] {
  const [mode, setMode] = useState<DisplayMode>('both');
  useEffect(() => { AsyncStorage.getItem(KEY).then((v) => { if (v === 'table' || v === 'charts' || v === 'both') setMode(v); }).catch(() => {}); }, []);
  const set = useCallback((m: DisplayMode) => { setMode(m); AsyncStorage.setItem(KEY, m).catch(() => {}); }, []);
  return [mode, set];
}

type Colors = { text: string; textSecondary: string; backgroundElement: string; backgroundSelected: string };

export function DisplayModeToggle({ mode, onChange, colors }: { mode: DisplayMode; onChange: (m: DisplayMode) => void; colors: Colors }) {
  return <View style={s.toggle} accessibilityRole="radiogroup">
    {DISPLAY_MODES.map((m) => <Pressable key={m} accessibilityRole="radio" accessibilityState={{ selected: mode === m }} onPress={() => onChange(m)}
      style={[s.pill, { backgroundColor: mode === m ? Brand.primary : colors.backgroundElement, borderColor: colors.backgroundSelected }]}>
      <Text style={{ color: mode === m ? '#fff' : colors.text, fontFamily: Fonts.sans, fontSize: 12, fontWeight: '800' }}>{LABEL[m]}</Text>
    </Pressable>)}
  </View>;
}

const TONE = { positive: Brand.positive, negative: Brand.negative, neutral: '#8b95a5' } as const;

/** Horizontal bars around a zero line. Tap a bar to read its exact value. Plain Views: no chart library, wraps on narrow screens. */
export function BarChart({ spec, colors }: { spec: ChartSpec; colors: Colors }) {
  const [picked, setPicked] = useState<string | null>(null);
  const span = spec.max - spec.min || 1;
  const zero = ((0 - spec.min) / span) * 100;
  return <View style={[s.card, { backgroundColor: colors.backgroundElement }]}>
    <Text style={[s.title, { color: colors.text }]}>{spec.title}</Text>
    {spec.data.map((d) => {
      const end = ((d.value - spec.min) / span) * 100;
      const left = Math.min(zero, end), width = Math.max(1.5, Math.abs(end - zero));
      const on = picked === d.label;
      return <Pressable key={d.label} onPress={() => setPicked(on ? null : d.label)} accessibilityRole="button" accessibilityLabel={`${d.label}: ${d.display}`} style={s.row}>
        <Text style={[s.label, { color: colors.textSecondary }]} numberOfLines={2}>{d.label}</Text>
        <View style={[s.track, { backgroundColor: colors.backgroundSelected }]}>
          <View style={[s.bar, { left: `${left}%`, width: `${width}%`, backgroundColor: TONE[d.tone], opacity: on ? 1 : 0.85 }]} />
          <View style={[s.zero, { left: `${zero}%`, backgroundColor: colors.textSecondary }]} />
        </View>
        <Text style={[s.value, { color: colors.text, fontWeight: on ? '900' : '700' }]}>{d.display}</Text>
      </Pressable>;
    })}
    {spec.unavailable.length ? <Text style={[s.note, { color: colors.textSecondary }]}>Not available: {spec.unavailable.join(', ')}</Text> : null}
    {spec.note ? <Text style={[s.note, { color: colors.textSecondary }]}>{spec.note}</Text> : null}
  </View>;
}

export function MarketsCharts({ specs, colors }: { specs: ChartSpec[]; colors: Colors }) {
  if (!specs.length) return <Text style={[s.note, { color: colors.textSecondary }]}>No chart data is available for this stock; the tables show what exists.</Text>;
  const win = useWindowDimensions().width;
  const width = Math.min(win - 32, contentMaxWidth(layoutClass(win)));
  return <View style={s.grid}>{specs.map((spec) => <View key={spec.id} style={[s.cell, { flexBasis: chartBasis(width) }]}><BarChart spec={spec} colors={colors} /></View>)}</View>;
}

/** Daily closes as thin columns from the lowest stored close; tap or drag along the chart to read a date and close. No data is drawn beyond the last stored point. */
export function PriceChart({ model, colors }: { model: PriceChartModel; colors: Colors }) {
  const [w, setW] = useState(0);
  const [i, setI] = useState<number | null>(null);
  const H = 120;
  const n = model.columns.length;
  const colW = w > 0 ? w / n : 0;
  const pick = (x: number) => setI(Math.max(0, Math.min(n - 1, Math.floor(x / (colW || 1)))));
  const active = i == null ? model.last : model.columns[i];
  const up = (model.changePct ?? 0) >= 0;
  const tone = up ? Brand.positive : Brand.negative;
  const f = (v: number) => v.toFixed(Math.abs(v) >= 100 ? 1 : 2);
  return <View style={[s.card, { backgroundColor: colors.backgroundElement }]}>
    <Text style={[s.title, { color: colors.text }]}>Price history ({model.currency || 'listing currency'})</Text>
    <Text style={[s.note, { color: colors.text, fontWeight: '800', marginTop: 0 }]}>{active.date}: {f(active.close)} {model.currency}{model.changePct == null ? '' : ` • ${model.changePct >= 0 ? '+' : ''}${model.changePct.toFixed(1)}% over the period shown`}</Text>
    <View style={{ flexDirection: 'row', gap: 6, marginTop: 6 }}>
      <View style={{ justifyContent: 'space-between', height: H, width: 44 }}>
        <Text style={[s.note, { color: colors.textSecondary, marginTop: 0 }]}>{f(model.max)}</Text><Text style={[s.note, { color: colors.textSecondary, marginTop: 0 }]}>{f(model.min)}</Text>
      </View>
      <Pressable accessibilityRole="adjustable" accessibilityLabel={`Price history, last close ${f(model.last.close)} on ${model.last.date}`}
        onLayout={(e: LayoutChangeEvent) => setW(Math.round(e.nativeEvent.layout.width))}
        onPress={(e) => pick(e.nativeEvent.locationX)} onTouchMove={(e) => pick(e.nativeEvent.locationX)}
        style={{ flex: 1, minWidth: 0, height: H, flexDirection: 'row', alignItems: 'flex-end', borderBottomWidth: 1, borderBottomColor: colors.backgroundSelected }}>
        {model.columns.map((c, k) => <View key={c.date} style={{ width: colW || undefined, flex: colW ? undefined : 1, height: 3 + c.ratio * (H - 3), backgroundColor: tone, opacity: i == null || i === k ? 0.9 : 0.35, borderTopLeftRadius: 1, borderTopRightRadius: 1 }} />)}
      </Pressable>
    </View>
    <View style={{ flexDirection: 'row', justifyContent: 'space-between', marginLeft: 50 }}>
      <Text style={[s.note, { color: colors.textSecondary }]}>{model.first.date}</Text><Text style={[s.note, { color: colors.textSecondary }]}>{model.last.date}</Text>
    </View>
    {model.stale ? <Text style={[s.note, { color: Brand.warning, fontWeight: '800' }]}>The stored history is out of date; the chart stops at its last stored day.</Text> : null}
    {model.notes.map((t) => <Text key={t} style={[s.note, { color: colors.textSecondary }]}>{t}</Text>)}
  </View>;
}

const s = StyleSheet.create({
  toggle: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginVertical: Spacing.two },
  pill: { borderWidth: 1, borderRadius: Radius.lg, paddingHorizontal: 14, paddingVertical: 8, minHeight: 36, justifyContent: 'center' },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  cell: { flexGrow: 1, flexBasis: 300, minWidth: 0 },
  card: { borderRadius: Radius.lg, padding: Spacing.three },
  title: { fontFamily: Fonts.sans, fontSize: 13, fontWeight: '900', marginBottom: 8 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, minHeight: 32 },
  label: { fontFamily: Fonts.sans, fontSize: 11, flexBasis: '30%', flexShrink: 1, minWidth: 0 },
  track: { flex: 1, height: 12, borderRadius: 6, overflow: 'hidden', position: 'relative' },
  bar: { position: 'absolute', top: 0, bottom: 0, borderRadius: 6 },
  zero: { position: 'absolute', top: 0, bottom: 0, width: 1 },
  value: { fontFamily: Fonts.sans, fontSize: 11, minWidth: 54, textAlign: 'right', flexShrink: 0 },
  note: { fontFamily: Fonts.sans, fontSize: 10.5, marginTop: 6 },
});
