import { View } from 'react-native';
import { router } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbScreen, SmbText, useSmbLang } from '@/components/smb-ui';
import { WorkspaceSwitcher } from '@/components/workspace-switcher';
import { WORKSPACE_TEXT, useWorkspace } from '@/lib/workspace';

/** BIAP Research (FDA) shell. Only for authorised users (server list); everyone else is sent back. No research data is created here. */
export default function ResearchScreen() {
  const lang = useSmbLang();
  const { allowed, loaded, workspace } = useWorkspace();
  if (loaded && !allowed.includes('research')) return <SmbScreen title="BIAP Research" lang={lang}>
    <View style={{ alignItems: 'flex-end' }}><WorkspaceSwitcher /></View>
    <SmbCard><SmbText bold>Not available</SmbText><SmbText secondary small>The research workspace is for authorised users only.</SmbText></SmbCard>
    <SmbButton label="Open BIAP Markets" onPress={() => router.replace('/' as never)} /></SmbScreen>;
  return <SmbScreen title="BIAP Research" lang={lang} busy={!loaded}>
    <View style={{ alignItems: 'flex-end' }}><WorkspaceSwitcher /></View>
    <SmbCard><SmbText secondary small>{WORKSPACE_TEXT.research.sub}</SmbText></SmbCard>
    <SmbCard tone={Brand.warning}><SmbText bold>Status of this workspace</SmbText>
      <SmbText secondary small>Formula, component and coefficient experiments and agent performance comparison are not available in this build. No research data is created or shown here.</SmbText></SmbCard>
    <SmbCard><SmbText bold>Existing research-related screens</SmbText>
      <SmbButton label="Track record" onPress={() => router.push('/track-record' as never)} tone="#0ea5e9" />
      <SmbButton label="Credit Lab" onPress={() => router.push('/credit-lab' as never)} tone="#0ea5e9" />
      <SmbButton label="Audit Analysis" onPress={() => router.push('/audit' as never)} tone="#0ea5e9" /></SmbCard>
    {workspace !== 'research' ? <SmbText secondary small>Switch workspace in Profile & Settings to make Research your active workspace.</SmbText> : null}
  </SmbScreen>;
}
