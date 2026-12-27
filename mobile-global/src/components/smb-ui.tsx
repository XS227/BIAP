import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View, useColorScheme } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router } from 'expo-router';
import type { ReactNode } from 'react';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing } from '@/constants/theme';
import { smbText, type SmbLang } from '@/lib/smb-i18n';

/** UI language of the Small-business screens. English only for now: the no/sv/da/fi tables in smb-i18n.ts are empty and fall back to English. */
export function useSmbLang(): SmbLang { return 'en'; }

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
export function SmbChip({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) {
  const colors = useSmbColors();
  return <Pressable accessibilityRole="button" onPress={onPress} style={[s.chip, { backgroundColor: on ? Brand.primary : colors.backgroundElement }]}><Text style={{ color: on ? '#fff' : colors.text, fontFamily: Fonts.sans, fontSize: 11, fontWeight: '700' }}>{label}</Text></Pressable>;
}

export const smbStyles = StyleSheet.create({
  input: { borderWidth: 1, borderColor: '#cbd5e1', borderRadius: Radius.sm, padding: 10, minHeight: 44, fontSize: 12 },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', gap: 8, alignItems: 'center' },
  rowWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  field: { gap: 3, paddingVertical: 3 },
});
const s = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.four },
  max: { maxWidth: MaxContentWidth, width: '100%', alignSelf: 'center', gap: 10 },
  header: { paddingTop: Spacing.three, gap: 6 }, back: { alignSelf: 'flex-start', borderRadius: Radius.sm, paddingVertical: 6, paddingHorizontal: 12 },
  card: { borderRadius: Radius.md, padding: Spacing.three, gap: 6 },
  btn: { borderRadius: Radius.sm, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center', flexGrow: 1 }, btnText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  chip: { borderRadius: 16, paddingVertical: 8, paddingHorizontal: 12 },
});
