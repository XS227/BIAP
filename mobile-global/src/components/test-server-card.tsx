import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View, useColorScheme } from 'react-native';
import { Brand, Colors, Radius, Spacing } from '@/constants/theme';
import { BUILD_API_BASE, GLOBAL_API_BASE, globalBaseReady, isTestBuild, setGlobalApiBaseOverride } from '@/lib/global-api';
import { classifyFailure, failureMessage, maskBase } from '@/lib/net-failure';

/** Test builds only: which API server the app talks to, and a connection check that tells TLS / offline / timeout / server apart. Never shown in normal builds. */
export function TestServerCard() {
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const [current, setCurrent] = useState(GLOBAL_API_BASE);
  const [draft, setDraft] = useState('');
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { void globalBaseReady.then(() => setCurrent(GLOBAL_API_BASE)); }, []);
  if (!isTestBuild()) return null;

  const save = async () => {
    const ok = await setGlobalApiBaseOverride(draft);
    setCurrent(GLOBAL_API_BASE); setDraft('');
    setMsg(ok ? (draft.trim() ? 'Server address saved on this phone.' : 'Back to the address built into this app.') : 'That address is not accepted. Use https://host[:port][/path].');
  };
  const check = async () => {
    setBusy(true); setMsg('Checking…');
    const ctrl = new AbortController(); const timer = setTimeout(() => ctrl.abort(), 12_000); const t0 = Date.now();
    try {
      const r = await fetch(`${GLOBAL_API_BASE}/health`, { signal: ctrl.signal, headers: { Accept: 'application/json' } });
      setMsg(r.ok ? `Connected: the server answered in ${Date.now() - t0} ms.` : `The server answered with HTTP ${r.status}. The connection itself works.`);
    } catch (e) {
      const k = ctrl.signal.aborted ? 'timeout' : classifyFailure(e);
      setMsg(`${failureMessage(k)} [${k}]`);
    } finally { clearTimeout(timer); setBusy(false); }
  };
  return <View style={[s.card, { backgroundColor: colors.backgroundElement }]}>
    <Text style={[s.title, { color: colors.text }]}>Test server</Text>
    <Text style={[s.sub, { color: colors.textSecondary }]}>Now: {maskBase(current)}{current === BUILD_API_BASE ? ' (built-in)' : ' (set on this phone)'}</Text>
    <TextInput value={draft} onChangeText={setDraft} placeholder="https://host[:port]/path  (empty = built-in)" placeholderTextColor={colors.textSecondary} autoCapitalize="none" autoCorrect={false}
      style={[s.input, { color: colors.text, borderColor: colors.backgroundSelected }]} />
    <View style={s.row}>
      <Pressable onPress={() => { void save(); }} style={[s.btn, { borderColor: Brand.primary }]}><Text style={{ color: Brand.primary, fontWeight: '700' }}>Save address</Text></Pressable>
      <Pressable disabled={busy} onPress={() => { void check(); }} style={[s.btn, { borderColor: Brand.positive, opacity: busy ? 0.5 : 1 }]}><Text style={{ color: Brand.positive, fontWeight: '700' }}>Check connection</Text></Pressable>
    </View>
    {msg ? <Text style={[s.sub, { color: colors.textSecondary }]}>{msg}</Text> : null}
  </View>;
}
const s = StyleSheet.create({
  card: { borderRadius: Radius.lg, padding: Spacing.three, gap: Spacing.two },
  title: { fontSize: 15, fontWeight: '800' },
  sub: { fontSize: 12, lineHeight: 17 },
  input: { borderWidth: 1, borderRadius: Radius.md, paddingHorizontal: 10, paddingVertical: 8, fontSize: 13 },
  row: { flexDirection: 'row', gap: Spacing.two, flexWrap: 'wrap' },
  btn: { borderWidth: 1, borderRadius: Radius.md, paddingHorizontal: 12, paddingVertical: 8 },
});
