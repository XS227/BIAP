import {
  Tabs,
  TabList,
  TabTrigger,
  TabSlot,
  TabTriggerSlotProps,
  TabListProps,
} from 'expo-router/ui';
import { useEffect } from 'react';
import { router } from 'expo-router';
import { Image, Pressable, useColorScheme, View, StyleSheet, Text } from 'react-native';

import { isTabVisible, tabsFor, useWorkspace, type WorkspaceId } from '@/lib/workspace';
import { Colors, Brand, Fonts, MaxContentWidth, Spacing, BiapLogo } from '@/constants/theme';

/** A tab button only in the workspaces that list the route; otherwise the route stays reachable but has no button. */
function Slot({ w, route, label, accent, ...rest }: { w: WorkspaceId; route: string; label: string; accent?: string } & Partial<TabTriggerSlotProps>) {
  return isTabVisible(w, route) ? <TabButton accent={accent} {...(rest as TabTriggerSlotProps)}>{tabsFor(w).find((t) => t.route === route)?.title ?? label}</TabButton> : <HiddenTab />;
}

function OrdersSlot({ w, ...rest }: { w: WorkspaceId } & Partial<TabTriggerSlotProps>) {
  return w === 'markets' ? <TabButton accent={Brand.warning} {...(rest as TabTriggerSlotProps)}>Orders</TabButton> : <HiddenTab />;
}

export default function AppTabs() {
  const { workspace: w, needsChoice } = useWorkspace();
  // First launch: ask which workspace to use.
  useEffect(() => { if (needsChoice) { const t = setTimeout(() => { try { router.replace('/workspace' as never); } catch { /* navigator not ready yet */ } }, 0); return () => clearTimeout(t); } }, [needsChoice]);
  return (
    <Tabs>
      <TabSlot style={{ height: '100%' }} />
      <TabList asChild>
        <CustomTabList>
          <TabTrigger name="home" href="/" asChild>
            <Slot w={w} route="index" label="Home" accent={Brand.primary} />
          </TabTrigger>
          <TabTrigger name="market" href="/market" asChild>
            <Slot w={w} route="market" label="Market" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="orders" href="/orders" asChild>
            <OrdersSlot w={w} />
          </TabTrigger>
          <TabTrigger name="portfolio" href="/portfolio" asChild>
            <Slot w={w} route="portfolio" label="Portfolio" accent={Brand.secondary} />
          </TabTrigger>
          <TabTrigger name="kiasha" href="/kiasha" asChild>
            <Slot w={w} route="kiasha" label="Kiasha" accent={Brand.primary} />
          </TabTrigger>
          <TabTrigger name="smb-home" href={'/smb-home' as never} asChild>
            <Slot w={w} route="smb-home" label="Home" accent={Brand.primary} />
          </TabTrigger>
          <TabTrigger name="smb-modules" href={'/smb-modules' as never} asChild>
            <Slot w={w} route="smb-modules" label="Modules" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="smb-import" href={'/smb-import' as never} asChild>
            <Slot w={w} route="smb-import" label="Import Data" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="smb-advisor" href={'/smb-advisor' as never} asChild>
            <Slot w={w} route="smb-advisor" label="Business Advisor" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="research" href={'/research' as never} asChild>
            <Slot w={w} route="research" label="Research" accent={Brand.primary} />
          </TabTrigger>
          <TabTrigger name="more" href="/more" asChild>
            <Slot w={w} route="more" label="More" />
          </TabTrigger>
          {/* Routes reachable by navigation only (no tab button): expo-router/ui renders only routes that have a trigger. */}
          <TabTrigger name="track-record" href="/track-record" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="broker" href={'/broker' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="audit" href={'/audit' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="ai-analysis" href={'/ai-analysis' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="accounting" href={'/accounting' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-data" href={'/smb-data' as never} asChild>
            <Slot w={w} route="smb-data" label="Data" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="smb-results" href={'/smb-results' as never} asChild>
            <Slot w={w} route="smb-results" label="Results" accent={Brand.positive} />
          </TabTrigger>
          <TabTrigger name="smb-companies" href={'/smb-companies' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-accounting" href={'/smb-accounting' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-module" href={'/smb-module' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-scenario" href={'/smb-scenario' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-listed" href={'/smb-listed' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-analytics" href={'/smb-analytics' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="workspace" href={'/workspace' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-test-server" href={'/smb-test-server' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="analysis-path" href={'/analysis-path' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="global" href="/global" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="favorites" href="/favorites" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="data-connect" href="/data-connect" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="how-to" href="/how-to" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="register" href="/register" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="modules" href="/modules" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="module" href="/module" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="profile" href="/profile" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="credit-lab" href="/credit-lab" asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="stock/[code]" href={'/stock/[code]' as never} asChild>
            <HiddenTab />
          </TabTrigger>
        </CustomTabList>
      </TabList>
    </Tabs>
  );
}

/** A route with no visible tab button. */
function HiddenTab(_props: Partial<TabTriggerSlotProps>) { return null; }

type TabButtonProps = TabTriggerSlotProps & { accent?: string; children?: React.ReactNode };

export function TabButton({ children, isFocused, accent, ...props }: TabButtonProps) {
    const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = Colors[scheme ?? 'dark'];

  return (
    <Pressable {...props} style={({ pressed }) => [pressed && styles.pressed]}>
      <View
        style={[
          styles.tabButtonView,
          {
            backgroundColor: isFocused ? colors.backgroundSelected : 'transparent',
            borderBottomWidth: 2,
            borderBottomColor: isFocused ? (accent ?? Brand.primary) : 'transparent',
          },
        ]}
      >
        <Text
          style={[
            styles.tabLabel,
            { color: isFocused ? (accent ?? colors.text) : colors.textSecondary },
          ]}
        >
          {children}
        </Text>
      </View>
    </Pressable>
  );
}

export function CustomTabList(props: TabListProps) {
    const scheme = useColorScheme() === 'dark' ? 'dark' : 'light';
  const colors = Colors[scheme ?? 'dark'];

  return (
    <View style={[styles.tabListContainer, { backgroundColor: colors.background, borderTopColor: colors.backgroundElement }]}>
      <View style={[styles.innerContainer, { maxWidth: MaxContentWidth }]}>
        <Image source={BiapLogo} style={styles.brandLogo} resizeMode="contain" />
        <View style={styles.tabs}>{props.children}</View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  tabListContainer: {
    position: 'absolute',
    bottom: 0,
    width: '100%',
    borderTopWidth: 1,
    alignItems: 'center',
  },
  innerContainer: {
    width: '100%',
    flexDirection: 'row-reverse',
    alignItems: 'center',
    paddingHorizontal: Spacing.three,
    paddingVertical: Spacing.one,
    gap: Spacing.two,
  },
  brandLogo: {
    width: 64,
    height: 22,
    marginLeft: 'auto',
  },
  tabs: {
    flexDirection: 'row-reverse',
    gap: Spacing.one,
  },
  pressed: { opacity: 0.7 },
  tabButtonView: {
    paddingVertical: Spacing.two,
    paddingHorizontal: Spacing.three,
  },
  tabLabel: {
    fontFamily: Fonts.sans,
    fontSize: 14,
  },
});
