import { useMemo, useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View, useColorScheme } from 'react-native';
import { useGlobalSearchParams, usePathname } from 'expo-router';

import { NOT_ADVICE, NO_INVENTED_NUMBERS, guideForPath } from '@/lib/help-guides';
import { BottomTabInset, Brand, Colors, Fonts, Radius, Spacing } from '@/constants/theme';

const MODULE_NAMES: Record<string, string> = {
  financial: 'Financial Model',
  kpi: 'KPI Analysis',
  swot: 'SWOT',
  pricing: 'Pricing',
  unitEconomics: 'Unit Economics',
  forecasting: 'Forecasting',
  anomalies: 'Anomaly Detection',
  query: 'Data Query',
  journey: 'Customer Journey',
  crm: 'CRM',
  bizdev: 'Business Development',
};

export function ModuleHelpOverlay() {
  const pathname = usePathname();
  const params = useGlobalSearchParams<{ key?: string }>();
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = Colors[scheme];
  const [visible, setVisible] = useState(false);
  const guide = useMemo(() => {
    const g = guideForPath(pathname);
    const name = pathname === '/module' && typeof params.key === 'string' ? MODULE_NAMES[params.key] : undefined;
    return name ? { ...g, title: name } : g;
  }, [pathname, params.key]);

  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`Help for ${guide.title}`}
        onPress={() => setVisible(true)}
        style={({ pressed }) => [styles.helpButton, { opacity: pressed ? 0.78 : 1 }]}
      >
        <Text style={styles.helpButtonText}>?</Text>
      </Pressable>

      <Modal visible={visible} transparent animationType="slide" onRequestClose={() => setVisible(false)}>
        <View style={styles.modalRoot}>
          <Pressable style={StyleSheet.absoluteFill} onPress={() => setVisible(false)} />
          <View style={[styles.sheet, { backgroundColor: colors.backgroundElement }]}> 
            <View style={styles.sheetHeader}>
              <View style={styles.headerCopy}>
                <Text style={[styles.eyebrow, { color: Brand.primary }]}>BIAP GLOBAL GUIDE</Text>
                <Text style={[styles.title, { color: colors.text }]}>{guide.title}</Text>
              </View>
              <Pressable accessibilityLabel="Close help" onPress={() => setVisible(false)} style={[styles.closeButton, { backgroundColor: colors.backgroundSelected }]}> 
                <Text style={[styles.closeText, { color: colors.text }]}>×</Text>
              </Pressable>
            </View>

            <ScrollView contentContainerStyle={styles.scrollContent} showsVerticalScrollIndicator={false}>
              <Section title="What does this module do?" colors={colors}>
                <Text style={[styles.body, { color: colors.textSecondary }]}>{guide.does}</Text>
              </Section>

              <Section title="Inputs and data sources" colors={colors}>
                {guide.sources.map((item, index) => <Bullet key={`${index}-${item}`} text={item} colors={colors} />)}
                <Bullet text={NO_INVENTED_NUMBERS} colors={colors} />
              </Section>

              <Section title="What each item means" colors={colors}>
                {guide.items.map((item) => (
                  <View key={item.label} style={[styles.card, { borderColor: colors.backgroundSelected }]}>
                    <Text style={[styles.cardLabel, { color: colors.text }]}>{item.label}</Text>
                    <Text style={[styles.body, { color: colors.textSecondary }]}>{item.meaning}</Text>
                    <Text style={[styles.body, { color: colors.text }]}><Text style={{ fontWeight: '800' }}>How to read it: </Text>{item.read}</Text>
                  </View>
                ))}
              </Section>

              {guide.advice ? (
                <View style={[styles.caution, { borderColor: Brand.warning, backgroundColor: colors.background }]}>
                  <Text style={[styles.sectionTitle, { color: colors.text }]}>Important</Text>
                  <Text style={[styles.body, { color: colors.textSecondary }]}>{NOT_ADVICE}</Text>
                </View>
              ) : null}
            </ScrollView>
          </View>
        </View>
      </Modal>
    </>
  );
}

function Section({ title, colors, children }: { title: string; colors: (typeof Colors)['light'] | (typeof Colors)['dark']; children: React.ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={[styles.sectionTitle, { color: colors.text }]}>{title}</Text>
      {children}
    </View>
  );
}

function Bullet({ text, colors }: { text: string; colors: (typeof Colors)['light'] | (typeof Colors)['dark'] }) {
  return (
    <View style={styles.bulletRow}>
      <Text style={[styles.bulletMark, { color: Brand.primary }]}>•</Text>
      <Text style={[styles.body, styles.bulletText, { color: colors.textSecondary }]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  helpButton: {
    position: 'absolute',
    right: Spacing.three,
    bottom: BottomTabInset + Spacing.two,
    zIndex: 50,
    width: 36,
    height: 36,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 18,
    backgroundColor: Brand.primary,
    shadowColor: '#000',
    shadowOpacity: 0.13,
    shadowRadius: 7,
    shadowOffset: { width: 0, height: 3 },
    elevation: 4,
  },
  helpButtonText: { color: '#FFFFFF', fontFamily: Fonts.sans, fontWeight: '900', fontSize: 16, lineHeight: 18 },
  modalRoot: { flex: 1, justifyContent: 'flex-end', backgroundColor: 'rgba(4, 8, 20, 0.38)' },
  sheet: { maxHeight: '82%', borderTopLeftRadius: Radius.xl, borderTopRightRadius: Radius.xl, paddingTop: Spacing.three },
  sheetHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: Spacing.four, gap: Spacing.three },
  headerCopy: { flex: 1 },
  eyebrow: { fontFamily: Fonts.mono, fontSize: 12, fontWeight: '700', letterSpacing: 1.2 },
  title: { fontFamily: Fonts.sans, fontSize: 28, lineHeight: 34, fontWeight: '800', marginTop: Spacing.one },
  closeButton: { width: 42, height: 42, borderRadius: 21, alignItems: 'center', justifyContent: 'center' },
  closeText: { fontSize: 28, lineHeight: 30, fontWeight: '500' },
  scrollContent: { padding: Spacing.four, paddingBottom: BottomTabInset + Spacing.four },
  section: { marginBottom: Spacing.four },
  sectionTitle: { fontFamily: Fonts.sans, fontWeight: '800', fontSize: 17, marginBottom: Spacing.two },
  body: { fontFamily: Fonts.sans, fontSize: 15, lineHeight: 23 },
  bulletRow: { flexDirection: 'row', alignItems: 'flex-start', marginBottom: Spacing.two },
  bulletMark: { fontSize: 18, lineHeight: 23, marginRight: Spacing.two },
  bulletText: { flex: 1 },
  card: { borderWidth: 1, borderRadius: Radius.lg, padding: Spacing.three, marginBottom: Spacing.two, gap: 4 },
  cardLabel: { fontFamily: Fonts.sans, fontWeight: '800', fontSize: 15 },
  caution: { borderWidth: 1, borderRadius: Radius.lg, padding: Spacing.three, marginBottom: Spacing.four },
});
