import { useEffect } from 'react';
import { Tabs, router } from 'expo-router';
import { Text, useColorScheme, type ColorValue } from 'react-native';
import { Colors, Brand } from '@/constants/theme';
import { LogoutContext } from '@/lib/logout-context';
import { isTabVisible, tabsFor, useWorkspace } from '@/lib/workspace';

function TabIcon({ symbol, size }: { symbol: string; size: number }) {
  return <Text style={{ fontSize: size - 2, lineHeight: size }}>{symbol}</Text>;
}

type Props = { onLogout: () => void };

export default function AppTabs({ onLogout }: Props) {
  const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = Colors[scheme];
  const { workspace, needsChoice } = useWorkspace();
  const tab = (route: string) => tabsFor(workspace).find((t) => t.route === route);
  const opt = (route: string, title: string, symbol: string) => {
    if (!isTabVisible(workspace, route)) return { href: null };
    const label = tab(route)?.title ?? title;
    return { title: label, tabBarIcon: ({ size }: { size: number }) => <TabIcon symbol={tab(route)?.icon ?? symbol} size={size} />,
      // five tabs on a 360 dp phone: long labels ("Business Advisor", "Import Data") wrap to two lines instead of being cut off
      ...(label.length > 9 ? { tabBarLabel: ({ color }: { color: ColorValue }) => <Text numberOfLines={2} style={{ color, fontFamily: 'Vazirmatn_400Regular', fontSize: 10, textAlign: 'center', lineHeight: 12 }}>{label}</Text> } : {}) };
  };
  // First launch: ask which workspace to use.
  useEffect(() => { if (needsChoice) { const t = setTimeout(() => { try { router.replace('/workspace' as never); } catch { /* navigator not ready yet */ } }, 0); return () => clearTimeout(t); } }, [needsChoice]);
  return (
    <LogoutContext.Provider value={onLogout}>
      <Tabs screenOptions={{
        headerShown: false,
        tabBarStyle: { backgroundColor: colors.background, borderTopColor: colors.backgroundSelected },
        tabBarLabelStyle: { fontFamily: 'Vazirmatn_400Regular', fontSize: 10.5 },
        tabBarActiveTintColor: Brand.primary,
      }}>
        <Tabs.Screen name="index" options={opt('index', 'Home', '🏠')} />
        <Tabs.Screen name="market" options={opt('market', 'Market', '📈')} />
        <Tabs.Screen name="portfolio" options={opt('portfolio', 'Portfolio', '💼')} />
        <Tabs.Screen name="kiasha" options={opt('kiasha', 'Kiasha', '🧠')} />
        <Tabs.Screen name="smb-home" options={opt('smb-home', 'Home', '🏠')} />
        <Tabs.Screen name="smb-modules" options={opt('smb-modules', 'Modules', '🧩')} />
        <Tabs.Screen name="smb-import" options={opt('smb-import', 'Import Data', '📥')} />
        <Tabs.Screen name="smb-advisor" options={opt('smb-advisor', 'Business Advisor', '🧭')} />
        <Tabs.Screen name="research" options={opt('research', 'Research', '🔬')} />
        <Tabs.Screen name="more" options={opt('more', 'More', '•••')} />

        {/* Country/exchange selection is a shared flow, not a replacement for
            the normal BIAP modules. The route stays accessible from Home/Market. */}
        <Tabs.Screen name="global" options={{ href: null }} />
        <Tabs.Screen name="orders" options={{ href: null }} />
        <Tabs.Screen name="broker" options={{ href: null }} />
        <Tabs.Screen name="audit" options={{ href: null }} />
        <Tabs.Screen name="ai-analysis" options={{ href: null }} />
        <Tabs.Screen name="accounting" options={{ href: null }} />
        <Tabs.Screen name="smb-data" options={opt('smb-data', 'Data', '🗂️')} />
        <Tabs.Screen name="smb-results" options={opt('smb-results', 'Results', '📊')} />
        <Tabs.Screen name="smb-companies" options={{ href: null }} />
        <Tabs.Screen name="smb-accounting" options={{ href: null }} />
        <Tabs.Screen name="smb-test-server" options={{ href: null }} />
        <Tabs.Screen name="analysis-path" options={{ href: null }} />
        {/* Workspaces: the bottom tabs follow the chosen workspace (lib/workspace.ts). */}
        <Tabs.Screen name="smb-module" options={{ href: null }} />
        <Tabs.Screen name="smb-scenario" options={{ href: null }} />
        <Tabs.Screen name="smb-listed" options={{ href: null }} />
        <Tabs.Screen name="smb-analytics" options={{ href: null }} />
        <Tabs.Screen name="workspace" options={{ href: null }} />
        <Tabs.Screen name="favorites" options={{ href: null }} />
        <Tabs.Screen name="data-connect" options={{ href: null }} />
        <Tabs.Screen name="how-to" options={{ href: null }} />
        <Tabs.Screen name="stock/[code]" options={{ href: null }} />
        <Tabs.Screen name="register" options={{ href: null }} />
        <Tabs.Screen name="modules" options={{ href: null }} />
        <Tabs.Screen name="module" options={{ href: null }} />
        <Tabs.Screen name="profile" options={{ href: null }} />
        <Tabs.Screen name="track-record" options={{ href: null }} />
        <Tabs.Screen name="credit-lab" options={{ href: null }} />
      </Tabs>
    </LogoutContext.Provider>
  );
}
