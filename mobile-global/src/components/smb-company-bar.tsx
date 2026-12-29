import { useState } from 'react';
import { Modal, Pressable, Text, View, useColorScheme } from 'react-native';
import { router } from 'expo-router';
import { Brand, Colors, Fonts } from '@/constants/theme';
import { useCompanies } from '@/lib/smb-company';
import { companyTypeShort, typeBadgeColor } from '@/lib/smb-company-format';

/** Shows the active company (DEMO tag for the sample company). Tap: switch company or open company management. */
export function SmbCompanyBar() {
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const { companies, active, isDemo, switchTo, error } = useCompanies();
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState('');
  const pick = async (id: string) => {
    if (id === active?.id) { setOpen(false); return; }
    try { await switchTo(id); setMsg(''); setOpen(false); } catch { setMsg('Could not switch company.'); }
  };
  const name = active?.name || (error ? 'Company unavailable' : 'My company');
  return <>
    <Pressable accessibilityRole="button" accessibilityLabel={`Company: ${name}${isDemo ? ' (demo)' : ''}. Tap to switch`} onPress={() => { setMsg(''); setOpen(true); }}
      style={{ borderWidth: 1, borderColor: isDemo ? Brand.warning : colors.backgroundSelected, backgroundColor: colors.backgroundElement, borderRadius: 30, paddingHorizontal: 12, paddingVertical: 7, flexDirection: 'row', alignItems: 'center', gap: 6, flexShrink: 1, maxWidth: '100%' }}>
      <Text style={{ fontSize: 12 }}>🏢</Text>
      <Text numberOfLines={1} style={{ color: colors.text, fontFamily: Fonts.sans, fontWeight: '800', fontSize: 11.5, flexShrink: 1 }}>{name}</Text>
      {active ? <Text style={{ color: '#fff', backgroundColor: typeBadgeColor(active.companyType), fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900', paddingHorizontal: 6, paddingVertical: 1, borderRadius: 8, overflow: 'hidden' }}>{companyTypeShort(active.companyType).toUpperCase()}</Text> : null}
      {isDemo ? <Text style={{ color: '#fff', backgroundColor: Brand.warning, fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900', paddingHorizontal: 6, paddingVertical: 1, borderRadius: 8, overflow: 'hidden' }}>DEMO</Text> : null}
      <Text style={{ color: colors.textSecondary, fontSize: 10 }}>▾</Text>
    </Pressable>
    <Modal transparent animationType="fade" visible={open} onRequestClose={() => setOpen(false)}>
      <Pressable accessibilityLabel="Close company menu" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 24 }}>
        <Pressable onPress={() => undefined} style={{ backgroundColor: colors.backgroundElement, borderRadius: 16, padding: 14, gap: 8, maxWidth: 420, width: '100%', alignSelf: 'center', maxHeight: '85%' }}>
          <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 15, fontWeight: '900' }}>Switch company</Text>
          <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>Each company has its own data, results, reports and connections.</Text>
          {companies.map((c) => <Pressable key={c.id} accessibilityRole="button" onPress={() => void pick(c.id)}
            style={{ borderWidth: 1, borderColor: c.id === active?.id ? Brand.primary : colors.backgroundSelected, borderRadius: 12, padding: 12, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <View style={{ flex: 1, minWidth: 0 }}>
              <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 13, fontWeight: '800' }}>{c.name}{c.id === active?.id ? '  ✓' : ''}</Text>
              <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10 }}>{[companyTypeShort(c.companyType), c.currency, c.country, c.industry].filter(Boolean).join(' · ')}</Text>
            </View>
            {c.demo ? <Text style={{ color: Brand.warning, fontFamily: Fonts.mono, fontSize: 10, fontWeight: '900' }}>DEMO</Text> : null}
          </Pressable>)}
          {msg ? <Text style={{ color: Brand.negative, fontSize: 11 }}>{msg}</Text> : null}
          <Pressable accessibilityRole="button" onPress={() => { setOpen(false); router.push('/smb-companies' as never); }} style={{ alignItems: 'center', padding: 10, borderRadius: 12, backgroundColor: Brand.primary }}><Text style={{ color: '#fff', fontWeight: '800', fontSize: 12 }}>Manage companies</Text></Pressable>
          <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignItems: 'center', padding: 8 }}><Text style={{ color: colors.textSecondary, fontSize: 12 }}>Cancel</Text></Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  </>;
}
