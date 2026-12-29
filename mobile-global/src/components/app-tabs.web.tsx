import {
  Tabs,
  TabList,
  TabTrigger,
  TabSlot,
  TabTriggerSlotProps,
  TabListProps,
} from 'expo-router/ui';
import { Image, Pressable, useColorScheme, View, StyleSheet, Text } from 'react-native';

import { Colors, Brand, Fonts, MaxContentWidth, Spacing, BiapLogo } from '@/constants/theme';

export default function AppTabs() {
  return (
    <Tabs>
      <TabSlot style={{ height: '100%' }} />
      <TabList asChild>
        <CustomTabList>
          <TabTrigger name="home" href="/" asChild>
            <TabButton accent={Brand.primary}>Home</TabButton>
          </TabTrigger>
          <TabTrigger name="market" href="/market" asChild>
            <TabButton accent={Brand.positive}>Market</TabButton>
          </TabTrigger>
          <TabTrigger name="orders" href="/orders" asChild>
            <TabButton accent={Brand.warning}>Orders</TabButton>
          </TabTrigger>
          <TabTrigger name="portfolio" href="/portfolio" asChild>
            <TabButton accent={Brand.secondary}>Portfolio</TabButton>
          </TabTrigger>
          <TabTrigger name="kiasha" href="/kiasha" asChild>
            <TabButton accent={Brand.primary}>Kiasha</TabButton>
          </TabTrigger>
          <TabTrigger name="more" href="/more" asChild>
            <TabButton>More</TabButton>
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
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-results" href={'/smb-results' as never} asChild>
            <HiddenTab />
          </TabTrigger>
          <TabTrigger name="smb-accounting" href={'/smb-accounting' as never} asChild>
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
