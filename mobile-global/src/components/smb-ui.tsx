import { ActivityIndicator, Alert, Platform, Pressable, ScrollView, StyleSheet, Text, View, useColorScheme, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router } from 'expo-router';
import type { ReactNode } from 'react';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing } from '@/constants/theme';
import { smbText, type SmbLang } from '@/lib/smb-i18n';

/** UI language of the Small-business screens. English only for now: the no/sv/da/fi tables in smb-i18n.ts are empty and fall back to English. */
export function useSmbLang(): SmbLang { return 'en'; }

/** Yes/No confirmation that works on Android and on the web. */
export function askConfirm(title: string, message: string, okLabel = 'Confirm'): Promise<boolean> {
  if (Platform.OS === 'web') return Promise.resolve(typeof window !== 'undefined' && window.confirm(`${title}\n\n${message}`));
  return new Promise((resolve) => Alert.alert(title, message, [{ text: 'Cancel', style: 'cancel', onPress: () => resolve(false) }, { text: okLabel, onPress: () => resolve(true) }], { cancelable: true, onDismiss: () => resolve(false) }));
}

export function useSmbColors() { return useColorScheme() === 'dark' ? Colors.dark : Colors.light; }

export function SmbScreen({ title, lang, busy, children }: { title: string; lang: SmbLang; busy?: boolean; children: ReactNode }) {
  const colors = useSmbColors();
  return <SafeAreaView style={[s.safe, { backgroundColor: colors.background }]}><ScrollView contentContainerStyle={s.content} keyboardShouldPersistTaps="handled"><View style={s.max}>
    <View style={s.header}>
      <Pressable accessibilityRole="button" onPress={() => router.back()} style={[s.back, { backgroundColor: colors.backgroundElement }]}><Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 12 }}>← {smbText(lang, 'back')}</Text></Pressable>
      <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 22, fontWeight: '900' }}>{title}</Text>
      <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>{smbText(lang, 'privacy')}</Text>
    </View>
    {busy ? <ActivityIndicator style={{ marginVertical: 8 }} /> : null}
    {children}
    <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 9.5, marginTop: 6 }}>{smbText(lang, 'notice')}</Text>
  </View></ScrollView></SafeAreaView>;
}

export function SmbCard({ children, tone }: { children: ReactNode; tone?: string }) {
  const colors = useSmbColors();
  return <View style={[s.card, { backgroundColor: colors.backgroundElement }, tone ? { borderWidth: 1, borderColor: tone } : null]}>{children}</View>;
}
export function SmbText({ children, bold, small, secondary, color }: { children: ReactNode; bold?: boolean; small?: boolean; secondary?: boolean; color?: string }) {
  const colors = useSmbColors();
  return <Text style={{ color: color || (secondary ? colors.textSecondary : colors.text), fontFamily: Fonts.sans, fontSize: small ? 10.5 : 12, fontWeight: bold ? '800' : '400' }}>{children}</Text>;
}
export function SmbButton({ label, onPress, tone = Brand.primary, disabled = false }: { label: string; onPress: () => void; tone?: string; disabled?: boolean }) {
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={[s.btn, { backgroundColor: disabled ? '#94a3b8' : tone }]}><Text style={s.btnText}>{label}</Text></Pressable>;
}
/** A labelled on/off switch row (label wraps, switch never shrinks). */
export function SmbSwitch({ label, value, onChange, disabled, hint }: { label: string; value: boolean; onChange: (v: boolean) => void; disabled?: boolean; hint?: string }) {
  const colors = useSmbColors();
  return <Pressable accessibilityRole="switch" accessibilityState={{ checked: value, disabled: !!disabled }} disabled={disabled} onPress={() => onChange(!value)} style={{ flexDirection: 'row', alignItems: 'center', gap: 10, opacity: disabled ? 0.5 : 1, minHeight: 44 }}>
    <View style={{ flex: 1, minWidth: 0 }}><Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 12, fontWeight: '700' }}>{label}</Text>{hint ? <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>{hint}</Text> : null}</View>
    <View style={{ width: 46, height: 26, borderRadius: 13, backgroundColor: value ? Brand.positive : '#94a3b8', padding: 3, alignItems: value ? 'flex-end' : 'flex-start' }}><View style={{ width: 20, height: 20, borderRadius: 10, backgroundColor: '#fff' }} /></View>
  </Pressable>;
}
export function SmbBadge({ label, color }: { label: string; color: string }) {
  return <View style={{ alignSelf: 'flex-start', borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2, backgroundColor: `${color}22`, borderWidth: 1, borderColor: color }}><Text style={{ color, fontFamily: Fonts.sans, fontSize: 10.5, fontWeight: '800' }}>{label}</Text></View>;
}
export function SmbChip({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  const colors = useSmbColors();
  return <Pressable accessibilityRole="button" onPress={onPress} style={[s.chip, { backgroundColor: on ? Brand.primary : colors.backgroundElement }]}><Text style={{ color: on ? '#fff' : colors.text, fontFamily: Fonts.sans, fontSize: 11, fontWeight: '700' }}>{label}</Text></Pressable>;
}

/** Label left (wraps, never pushes the value out), value right (never shrinks). Fixes long ratio names overflowing on narrow phones. */
export function SmbRow({ label, value, color }: { label: string; value: string; color?: string }) {
  const colors = useSmbColors();
  return <View style={{ flexDirection: 'row', gap: 10, alignItems: 'flex-start', paddingVertical: 2 }}>
    <Text style={{ flex: 1, flexShrink: 1, color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 11.5 }}>{label}</Text>
    <Text style={{ flexShrink: 0, maxWidth: '45%', textAlign: 'right', color: color || colors.text, fontFamily: Fonts.sans, fontSize: 11.5, fontWeight: '800' }}>{value}</Text>
  </View>;
}

/** Columns follow the window: 1 on a phone, 2 on a tablet or an unfolded foldable, 3 on a wide tablet (re-evaluated when the window changes). */
export function smbColumns(width: number): number { return width >= 1100 ? 3 : width >= 700 ? 2 : 1; }
export function SmbGrid({ children }: { children: ReactNode[] | ReactNode }) {
  const { width } = useWindowDimensions();
  const cols = smbColumns(width);
  const items = (Array.isArray(children) ? children : [children]).filter(Boolean) as ReactNode[];
  return <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 10 }}>{items.map((c, i) => <View key={i} style={{ flexBasis: cols === 1 ? '100%' : `${100 / cols - 2}%`, flexGrow: 1, minWidth: 0 }}>{c}</View>)}</View>;
}

export const smbStyles = StyleSheet.create({
  input: { borderWidth: 1, borderColor: '#cbd5e1', borderRadius: Radius.sm, padding: 10, minHeight: 44, fontSize: 12 },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', gap: 8, alignItems: 'center' },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  field: { gap: 3, paddingVertical: 3 },
});
const s = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.four },
  max: { maxWidth: Math.max(MaxContentWidth, 1100), width: '100%', minWidth: 0, alignSelf: 'center', gap: 10 },
  header: { paddingTop: Spacing.three, gap: 6 }, back: { alignSelf: 'flex-start', borderRadius: Radius.sm, paddingVertical: 6, paddingHorizontal: 12 },
  card: { borderRadius: Radius.md, padding: Spacing.three, gap: 6 },
  btn: { borderRadius: Radius.sm, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center', flexGrow: 1, minWidth: 140, flexShrink: 1 }, btnText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  chip: { borderRadius: 16, paddingVertical: 8, paddingHorizontal: 12 },
});
