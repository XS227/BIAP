import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { Brand } from '@/constants/theme';
import { SmbChip, SmbText, smbStyles, useSmbColors } from '@/components/smb-ui';
import { formatPeriod, monthName, parsePeriod, periodLabel } from '@/lib/smb-format';

/** Period picker built from plain React Native parts (no native module, works on Android and web). The value is always '' or 'YYYY' / 'YYYY-MM'. */
export function SmbDateField({ value, onChange, granularity, label, required }: { value: string; onChange: (v: string) => void; granularity: 'year' | 'month' | 'both'; label: string; required?: boolean }) {
  const colors = useSmbColors();
  const [open, setOpen] = useState(false);
  const now = new Date().getFullYear();
  const p = parsePeriod(value);
  const [viewYear, setViewYear] = useState<number | null>(null);   // browsing only: the value changes when a year ("Use ...") or month is chosen
  const year = viewYear ?? p?.year ?? (granularity === 'year' ? now - 1 : now);
  const step = (d: number) => setViewYear(Math.min(2100, Math.max(1990, year + d)));
  const shown = periodLabel(value);
  const pick = (v: string, close: boolean) => { onChange(v); setViewYear(null); if (close) setOpen(false); };
  return <View style={{ gap: 3 }}>
    {label ? <SmbText small bold>{label}{required ? ' *' : ''}</SmbText> : null}
    <Pressable accessibilityRole="button" accessibilityLabel={`${label}: ${shown || 'choose'}`} onPress={() => setOpen(!open)} style={[smbStyles.input, { justifyContent: 'center', minHeight: 40, paddingVertical: 6 }]}>
      <SmbText color={shown ? colors.text : '#94a3b8'}>{shown || 'Choose period'}{value ? `  (${value})` : ''}  ▾</SmbText>
    </Pressable>
    {open ? <View style={{ gap: 6, paddingVertical: 4 }}>
      <View style={smbStyles.rowBetween}>
        <SmbChip label="‹" on={false} onPress={() => step(-1)} />
        <SmbText bold>{year}</SmbText>
        <SmbChip label="›" on={false} onPress={() => step(1)} />
      </View>
      {granularity === 'year' ? <SmbChip label={`Use ${year}`} on={Boolean(p && p.month === null)} onPress={() => pick(formatPeriod(year, null), true)} /> : <View style={smbStyles.rowWrap}>
        {granularity === 'both' ? <SmbChip label="Whole year" on={Boolean(p && p.month === null)} onPress={() => pick(formatPeriod(year, null), true)} /> : null}
        {Array.from({ length: 12 }, (_, i) => i + 1).map((m) => <SmbChip key={m} label={monthName(m).slice(0, 3)} on={p?.month === m && p.year === year} onPress={() => pick(formatPeriod(year, m), true)} />)}
      </View>}
      {value ? <Pressable accessibilityRole="button" onPress={() => pick('', true)}><SmbText small color={Brand.primary}>Clear</SmbText></Pressable> : null}
    </View> : null}
  </View>;
}
