import { useState } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { accountChoices, type ChartAccounts, type ChartVatCodes } from '@/lib/accounting-format';

/** Full chart picker (search + scroll) for one journal line. */
export function AccountPicker({ line, accounts, vatCodes, inputVatAccount, colors, disabled, onPick }: {
  line: { kind?: string; account: string | null }; accounts: ChartAccounts; vatCodes: ChartVatCodes; inputVatAccount?: string;
  colors: { text: string; background: string; backgroundSelected: string; textSecondary: string }; disabled?: boolean; onPick: (code: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const choices = accountChoices(line, accounts, vatCodes, inputVatAccount, query);
  const close = () => { setOpen(false); setQuery(''); };
  return <View>
    <Pressable disabled={disabled} onPress={() => setOpen(true)} style={[s.open, { borderColor: colors.backgroundSelected }]} accessibilityRole="button">
      <Text style={{ color: colors.text, fontWeight: '800', fontSize: 12 }}>{line.account ? 'Change account' : 'Choose account'} ▾</Text>
    </Pressable>
    <Modal visible={open} animationType="slide" onRequestClose={close}>
      <View style={[s.sheet, { backgroundColor: colors.background }]}>
        <TextInput value={query} onChangeText={setQuery} placeholder="Search number or name" placeholderTextColor="#94a3b8" autoCapitalize="none"
          accessibilityLabel="Search accounts" style={[s.input, { color: colors.text, borderColor: colors.backgroundSelected }]} />
        <ScrollView keyboardShouldPersistTaps="handled">
          {choices.map(([code, a]) => <Pressable key={code} onPress={() => { close(); onPick(code); }} style={[s.row, { borderColor: colors.backgroundSelected }]}>
            <Text style={{ color: colors.text, fontSize: 14, fontWeight: code === line.account ? '900' : '500' }}>{code}  {a.name}</Text>
            <Text style={{ color: colors.textSecondary, fontSize: 10 }}>{a.type}</Text>
          </Pressable>)}
          {choices.length === 0 ? <Text style={{ color: colors.textSecondary, padding: 10 }}>No account matches.</Text> : null}
        </ScrollView>
        <Pressable onPress={close} style={s.close}><Text style={{ color: '#fff', fontWeight: '800' }}>Close</Text></Pressable>
      </View>
    </Modal>
  </View>;
}
const s = StyleSheet.create({
  open: { borderWidth: 1, borderRadius: 8, paddingVertical: 8, paddingHorizontal: 12, alignSelf: 'flex-start' },
  sheet: { flex: 1, paddingHorizontal: 16, paddingTop: 48, paddingBottom: 24, gap: 10 },
  input: { borderWidth: 1, borderRadius: 8, padding: 10, minHeight: 44 }, row: { borderBottomWidth: 1, paddingVertical: 12 },
  close: { backgroundColor: '#64748b', borderRadius: 8, padding: 12, alignItems: 'center' },
});
