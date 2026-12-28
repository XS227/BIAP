import { useEffect, useState } from 'react';
import { TextInput } from 'react-native';
import { SmbButton, SmbCard, SmbScreen, SmbText, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { cleanBase, describeNetworkFailure, describeProbe } from '@/lib/smb-format';
import { clearSmbTestServer, getSmbTestServer, setSmbTestServer, SMB_TEST_BUILD } from '@/lib/smb-test-server';

/** Test builds only. Where the My Company screens send their requests while testing. The token is never shown again after saving. */
export default function SmbTestServerScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const [base, setBase] = useState('');
  const [token, setToken] = useState('');
  const [saved, setSaved] = useState<string | null>(null);
  const [msg, setMsg] = useState('');
  useEffect(() => { void getSmbTestServer().then(t => setSaved(t ? t.base : null)); }, []);
  const input = { color: colors.text, borderWidth: 1, borderColor: colors.textSecondary, borderRadius: 8, padding: 8, fontSize: 12 } as const;
  /** Asks the saved server for /global/smb/spec exactly like the app does, and says in plain words what came back. */
  const probe = async () => {
    const t = await getSmbTestServer();
    if (!t) { setMsg('No test server saved yet.'); return; }
    const url = `${t.base}/global/smb/spec`;
    try {
      const r = await fetch(url, { headers: { Accept: 'application/json', Authorization: `Bearer ${t.token}` } });
      const text = await r.text();
      let json: any = null; try { json = JSON.parse(text); } catch { json = null; }
      setMsg(describeProbe(url, r.status, json !== null && typeof json === 'object', json && typeof json.detail === 'string' ? json.detail : undefined, r.url));
    } catch (e) { setMsg(describeNetworkFailure(url, e instanceof Error ? e.message : '')); }
  };
  const save = async () => {
    if (!cleanBase(base)) { setMsg('The address must look like https://host or http://host:port.'); return; }
    if (!(await setSmbTestServer(base, token))) { setMsg('The token looks too short.'); return; }
    setToken(''); setSaved(cleanBase(base)); setMsg('Saved. Checking the server…');
    await probe();
  };
  if (!SMB_TEST_BUILD) return <SmbScreen title="Test server" lang={lang}><SmbText>This is not a test build.</SmbText></SmbScreen>;
  return <SmbScreen title="Test server" lang={lang}>
    <SmbCard>
      <SmbText bold>Current: {saved || 'none (normal server)'}</SmbText>
      <SmbText secondary small>Test build only. The address and token stay on this phone and are not part of the APK.</SmbText>
      <TextInput style={input} placeholder="https://test-address" placeholderTextColor={colors.textSecondary} autoCapitalize="none" autoCorrect={false} value={base} onChangeText={setBase} />
      <TextInput style={input} placeholder="Test token" placeholderTextColor={colors.textSecondary} autoCapitalize="none" autoCorrect={false} secureTextEntry value={token} onChangeText={setToken} />
      <SmbButton label="Save and check" onPress={() => void save()} />
      <SmbButton label="Check connection" tone="#0ea5e9" onPress={() => void probe()} />
      <SmbButton label="Remove test server" tone="#64748b" onPress={() => { void clearSmbTestServer().then(() => { setSaved(null); setMsg('Removed.'); }); }} />
      {msg ? <SmbText>{msg}</SmbText> : null}
    </SmbCard>
  </SmbScreen>;
}
