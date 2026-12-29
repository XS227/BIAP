import { useCallback, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View, useColorScheme, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { BottomTabInset, Brand, Colors, Fonts, Radius, Spacing } from '@/constants/theme';
import { ANALYSIS_PATHS, DATA_ENTRY_METHODS, pathById } from '@/lib/analysis-paths';
import { contentMaxWidth, layoutClass, responsiveStyles } from '@/lib/layout-class';
import { smbAvailable } from '@/lib/smb-api';

/** One screen for the three independent paths (?path=listed|smb|manual). Each action opens an existing screen; no data is shared between paths. */
export default function AnalysisPathScreen() {
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const params = useLocalSearchParams<{ path?: string }>();
  const path = pathById(params.path) ?? ANALYSIS_PATHS[0];
  const cls = layoutClass(useWindowDimensions().width);
  const s = responsiveStyles(base, cls);
  const [smbOn, setSmbOn] = useState<boolean | null>(null);
  useFocusEffect(useCallback(() => { if (path.needsSmbServer) smbAvailable().then(setSmbOn); else setSmbOn(true); }, [path.needsSmbServer]));
  const blocked = path.needsSmbServer && smbOn === false;
  return <SafeAreaView style={[s.safe, { backgroundColor: colors.background }]}><ScrollView contentContainerStyle={s.content}><View style={[s.max, { maxWidth: contentMaxWidth(cls) }]}>
    <Pressable onPress={() => router.back()} accessibilityRole="button"><Text style={[s.back, { color: Brand.primary }]}>‹ Back</Text></Pressable>
    <View style={[s.hero, { backgroundColor: colors.backgroundElement }]}>
      <Text style={s.icon}>{path.icon}</Text>
      <Text style={[s.title, { color: colors.text }]}>{path.title}</Text>
      <Text style={[s.body, { color: colors.textSecondary }]}>{path.summary}</Text>
      <Text style={[s.badge, { color: path.needsSharePrice ? Brand.warning : Brand.positive }]}>{path.needsSharePrice ? 'Uses exchange prices and public filings' : 'No share price or market value needed'}</Text>
    </View>
    {blocked ? <View style={[s.card, { backgroundColor: colors.backgroundElement, borderColor: Brand.warning, borderWidth: 1 }]}>
      <Text style={[s.cardTitle, { color: Brand.warning }]}>Not switched on for this server</Text>
      <Text style={[s.body, { color: colors.textSecondary }]}>The small-business service did not answer. Nothing is shown as available until the server confirms it.</Text>
    </View> : null}
    {path.id === 'smb' ? <Text style={[s.section, { color: colors.text }]}>Three ways to bring in your figures ({DATA_ENTRY_METHODS.length})</Text> : <Text style={[s.section, { color: colors.text }]}>Start here</Text>}
    {path.actions.map((a) => <Pressable key={a.id} disabled={blocked && path.needsSmbServer} onPress={() => router.push(a.route as never)} accessibilityRole="button"
      style={[s.card, { backgroundColor: colors.backgroundElement, opacity: blocked ? 0.5 : 1 }]}>
      <Text style={[s.cardTitle, { color: colors.text }]}>{a.title}</Text><Text style={[s.body, { color: colors.textSecondary }]}>{a.sub}</Text></Pressable>)}
    <Text style={[s.section, { color: colors.text }]}>What you get</Text>
    <View style={[s.card, { backgroundColor: colors.backgroundElement }]}>{path.outputs.map((o) => <Text key={o} style={[s.body, { color: colors.textSecondary }]}>• {o}</Text>)}</View>
    <Text style={[s.section, { color: colors.text }]}>Limits</Text>
    <View style={[s.card, { backgroundColor: colors.backgroundElement }]}>{path.limits.map((o) => <Text key={o} style={[s.body, { color: colors.textSecondary }]}>• {o}</Text>)}</View>
  </View></ScrollView></SafeAreaView>;
}

const base = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.four }, max: { width: '100%', alignSelf: 'center' },
  back: { fontFamily: Fonts.sans, fontSize: 13, fontWeight: '800', paddingVertical: 12 },
  hero: { borderRadius: Radius.lg, padding: 20 }, icon: { fontSize: 30 }, title: { fontFamily: Fonts.sans, fontSize: 24, fontWeight: '900', marginTop: 6 },
  body: { fontFamily: Fonts.sans, fontSize: 12, lineHeight: 19, marginTop: 5 }, badge: { fontFamily: Fonts.mono, fontSize: 10.5, fontWeight: '900', marginTop: 10 },
  section: { fontFamily: Fonts.sans, fontSize: 14, fontWeight: '900', marginTop: 20, marginBottom: 8 },
  card: { borderRadius: Radius.lg, padding: Spacing.three, marginBottom: 8 }, cardTitle: { fontFamily: Fonts.sans, fontSize: 13.5, fontWeight: '900' },
});
