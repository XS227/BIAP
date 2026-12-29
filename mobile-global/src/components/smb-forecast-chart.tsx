import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { Fonts } from '@/constants/theme';
import { SmbText, useSmbColors } from '@/components/smb-ui';
import { axisRange, fmtValue, type ChartRow } from '@/lib/smb-forecast-format';

const H = 130;

/** Column chart built from plain Views (no SVG dependency): history as a dot, forecast as a base marker inside a shaded interval band. Tap a column for exact values. */
export function SmbForecastChart({ rows, sid, currency, color }: { rows: ChartRow[]; sid: string; currency?: string | null; color: string }) {
  const colors = useSmbColors();
  const [sel, setSel] = useState<number | null>(null);
  const r = axisRange(rows);
  if (!r || !rows.length) return null;
  const y = (v: number) => H - ((v - r.min) / (r.max - r.min)) * H;
  const cur = sel !== null ? rows[sel] : null;
  return <View accessibilityLabel="Forecast chart: history, base forecast and interval band">
    <View style={{ flexDirection: 'row', height: H + 4, alignItems: 'flex-start' }}>
      {rows.map((p, i) => <Pressable key={p.period} accessibilityRole="button" accessibilityLabel={`${p.period} ${fmtValue(p.value, sid, currency)}`} onPress={() => setSel(sel === i ? null : i)} style={{ flex: 1, height: H + 4 }}>
        {p.kind === 'forecast' && p.low !== undefined && p.high !== undefined ? <View style={{ position: 'absolute', left: '15%', right: '15%', top: y(p.high), height: Math.max(2, y(p.low) - y(p.high)), backgroundColor: `${color}33`, borderWidth: 1, borderColor: `${color}88`, borderStyle: 'dashed' }} /> : null}
        {p.value !== undefined ? <View style={{ position: 'absolute', left: '25%', right: '25%', top: y(p.value) - 1.5, height: 3, backgroundColor: p.kind === 'history' ? colors.textSecondary : color }} /> : null}
        {sel === i ? <View style={{ position: 'absolute', top: 0, bottom: 0, left: '48%', width: 1, backgroundColor: colors.textSecondary }} /> : null}
      </Pressable>)}
    </View>
    <View style={{ flexDirection: 'row' }}>{rows.map((p, i) => <Text key={p.period} style={{ flex: 1, textAlign: 'center', color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 8 }}>{rows.length > 14 && i % 2 ? '' : p.period.slice(2)}</Text>)}</View>
    <SmbText small secondary>{cur ? `${cur.period} (${cur.kind === 'history' ? 'actual, entered' : 'forecast'}): ${fmtValue(cur.value, sid, currency)}${cur.low !== undefined ? `, range ${fmtValue(cur.low, sid, currency)} to ${fmtValue(cur.high, sid, currency)}` : ''}` : 'Tap a column for exact values. Grey = your entered months, coloured line = base forecast, shaded dashed band = range (not a confidence level).'}</SmbText>
  </View>;
}
