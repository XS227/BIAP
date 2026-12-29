import { useState } from 'react';
import { Modal, Pressable, Text, View, useColorScheme } from 'react-native';
import { router } from 'expo-router';
import { Brand, Colors, Fonts } from '@/constants/theme';
import { WORKSPACE_SHORT, WORKSPACE_TEXT, switcherOptions, useWorkspace, type WorkspaceId } from '@/lib/workspace';

/** Header pill showing the active workspace; tapping opens the three-workspace menu. Switching only changes the stored
 *  choice (menu + dashboard follow it); no saved data is touched. */
export function WorkspaceSwitcher() {
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const { workspace, allowed, list, choose } = useWorkspace();
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState('');
  const pick = async (id: WorkspaceId) => {
    if (id === workspace) { setOpen(false); return; }
    if (!(await choose(id))) { setMsg('This workspace is not available for your account.'); return; }
    setMsg(''); setOpen(false);
    router.replace(WORKSPACE_TEXT[id].home as never);
  };
  return <>
    <Pressable accessibilityRole="button" accessibilityLabel={`Workspace: ${WORKSPACE_SHORT[workspace]}. Tap to change`} onPress={() => { setMsg(''); setOpen(true); }}
      style={{ borderWidth: 1, borderColor: Brand.primary, borderRadius: 30, paddingHorizontal: 12, paddingVertical: 7, flexDirection: 'row', alignItems: 'center', gap: 6 }}>
      <Text style={{ fontSize: 12 }}>{WORKSPACE_TEXT[workspace].icon}</Text>
      <Text style={{ color: Brand.primary, fontFamily: Fonts.mono, fontWeight: '900', fontSize: 10.5, letterSpacing: 0.8 }}>{WORKSPACE_SHORT[workspace].toUpperCase()} ▾</Text>
    </Pressable>
    <Modal transparent animationType="fade" visible={open} onRequestClose={() => setOpen(false)}>
      <Pressable accessibilityLabel="Close workspace menu" onPress={() => setOpen(false)} style={{ flex: 1, backgroundColor: 'rgba(0,0,0,0.45)', justifyContent: 'center', padding: 24 }}>
        <Pressable onPress={() => undefined} style={{ backgroundColor: colors.backgroundElement, borderRadius: 16, padding: 14, gap: 8, maxWidth: 420, width: '100%', alignSelf: 'center' }}>
          <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 15, fontWeight: '900' }}>Change Workspace</Text>
          <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10.5 }}>Your saved data is not changed.</Text>
          {switcherOptions(workspace, allowed, list).map((o) => <Pressable key={o.id} accessibilityRole="button" disabled={!o.enabled} onPress={() => void pick(o.id)}
            style={{ opacity: o.enabled ? 1 : 0.5, borderWidth: 1, borderColor: o.active ? Brand.primary : colors.backgroundSelected, borderRadius: 12, padding: 12, flexDirection: 'row', alignItems: 'center', gap: 10 }}>
            <Text style={{ fontSize: 20 }}>{o.icon}</Text>
            <View style={{ flex: 1 }}>
              <Text style={{ color: colors.text, fontFamily: Fonts.sans, fontSize: 13, fontWeight: '800' }}>{o.label}{o.active ? '  ✓' : ''}</Text>
              {o.note ? <Text style={{ color: colors.textSecondary, fontFamily: Fonts.sans, fontSize: 10 }}>{o.note}</Text> : null}
            </View></Pressable>)}
          {msg ? <View><Text style={{ color: Brand.negative, fontSize: 11 }}>{msg}</Text></View> : null}
          <Pressable accessibilityRole="button" onPress={() => setOpen(false)} style={{ alignItems: 'center', padding: 8 }}><Text style={{ color: colors.textSecondary, fontSize: 12 }}>Cancel</Text></Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  </>;
}
