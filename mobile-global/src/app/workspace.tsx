import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { router } from 'expo-router';
import { Brand, Fonts } from '@/constants/theme';
import { SmbButton, SmbCard, SmbScreen, SmbText, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { WORKSPACE_IDS, WORKSPACE_TEXT, useWorkspace, type WorkspaceId } from '@/lib/workspace';

/** First launch: choose the workspace. Also used from Profile & Settings to switch. The choice is stored on the device. */
export default function WorkspaceScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const { workspace, allowed, list, loaded, needsChoice, choose } = useWorkspace();
  const [msg, setMsg] = useState('');
  const pick = async (id: WorkspaceId) => {
    if (!(await choose(id))) { setMsg('This workspace is not available for your account.'); return; }
    router.replace(WORKSPACE_TEXT[id].home as never);
  };
  const reasonFor = (id: WorkspaceId) => list?.find((w) => w.id === id)?.reason || (id === 'research' ? (list ? 'Research is available to authorised users only.' : 'Research could not be confirmed (server unreachable).') : '');
  return <SmbScreen title={needsChoice ? 'Choose your workspace' : 'Workspace'} lang={lang} busy={!loaded}>
    <SmbText secondary small>{needsChoice ? 'Pick where you want to work. You can change this later in Profile & Settings.' : `Current workspace: ${WORKSPACE_TEXT[workspace].title}.`}</SmbText>
    {WORKSPACE_IDS.map((id) => {
      const ok = allowed.includes(id);
      if (id === 'research' && !ok) return <SmbCard key={id}><View style={{ opacity: 0.6, gap: 4 }}>
        <Text style={{ fontSize: 22 }}>{WORKSPACE_TEXT[id].icon}</Text>
        <SmbText bold>{WORKSPACE_TEXT[id].title}</SmbText><SmbText secondary small>Not available</SmbText><SmbText secondary small>{reasonFor(id)}</SmbText></View></SmbCard>;
      return <Pressable key={id} accessibilityRole="button" onPress={() => void pick(id)} style={({ pressed }) => ({ opacity: pressed ? 0.8 : 1 })}>
        <SmbCard tone={workspace === id && !needsChoice ? Brand.primary : undefined}><View style={{ gap: 4 }}>
          <Text style={{ fontSize: 22 }}>{WORKSPACE_TEXT[id].icon}</Text>
          <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 15, fontWeight: '800' }}>{WORKSPACE_TEXT[id].title}{workspace === id && !needsChoice ? '  ✓' : ''}</Text>
          <SmbText secondary small>{WORKSPACE_TEXT[id].sub}</SmbText>
        </View></SmbCard></Pressable>;
    })}
    {msg ? <SmbText color={Brand.negative}>{msg}</SmbText> : null}
    {!needsChoice ? <SmbButton label="Back" onPress={() => router.back()} tone="#64748b" /> : null}
  </SmbScreen>;
}
