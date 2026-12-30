import { Alert, Linking } from 'react-native';
import Constants from 'expo-constants';
import { GLOBAL_API_BASE, globalBaseReady } from '@/lib/global-api';
import { channelOf, channelTitle, releasePath, releaseMatchesChannel, updateAvailable as updateAvailableFor, type Channel, type ReleaseInfo } from '@/lib/update-logic';

type GlobalRelease = ReleaseInfo;

const installedVersion = (): string => Constants.expoConfig?.version || '0.0.0';
const installedVersionCode = (): number | null => {
  const code = Constants.expoConfig?.android?.versionCode;
  return typeof code === 'number' ? code : null;
};
const installedChannel = (): Channel => channelOf((Constants.expoConfig?.extra as { channel?: string } | undefined)?.channel);
const installed = () => ({ version: installedVersion(), versionCode: installedVersionCode(), channel: installedChannel() });
const updateAvailable = (release: GlobalRelease): boolean => updateAvailableFor(release, installed());
const appTitle = (): string => channelTitle(installedChannel());

async function fetchRelease(): Promise<GlobalRelease> {
  await globalBaseReady;
  const response = await fetch(`${GLOBAL_API_BASE}${releasePath(installedChannel())}`, { headers: { Accept: 'application/json' } });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  const release = (await response.json()) as GlobalRelease;
  if (!release?.version) throw new Error('invalid release manifest');
  if (!releaseMatchesChannel(release, installedChannel())) throw new Error('release manifest belongs to another channel');
  return release;
}

function promptDownload(release: GlobalRelease) {
  const notes = release.changes?.length ? `\n\nWhat's new:\n• ${release.changes.slice(0, 5).join('\n• ')}` : '';
  Alert.alert(
    'Update available',
    `${appTitle()}\nInstalled: ${installedVersion()}\nNew version: ${release.version}${notes}`,
    [
      { text: 'Later', style: 'cancel' },
      { text: 'Download & install', onPress: () => { void Linking.openURL(release.apkUrl || (installedChannel() === 'beta' ? '' : 'https://biap.dadashi.no/global/download/BIAP-Global-latest.apk')); } },
    ],
  );
}

/** Startup check: prompts only when a newer, already published APK exists. */
export async function checkForUpdateSilently(): Promise<void> {
  try {
    const release = await fetchRelease();
    if (release.apkAvailable !== false && release.apkUrl !== null && updateAvailable(release)) promptDownload(release);
  } catch {
    // Offline or server unavailable: stay quiet on startup.
  }
}

/** Manual check from the More screen: always reports the result. */
export async function checkForUpdateInteractive(): Promise<void> {
  try {
    const release = await fetchRelease();
    if (!updateAvailable(release)) {
      Alert.alert(`${appTitle()} is up to date`, `Installed: ${installedVersion()}\n${installedChannel() === 'beta' ? 'Latest beta' : 'Latest'}: ${release.version}`);
      return;
    }
    if (release.apkAvailable === false || release.apkUrl === null) {
      Alert.alert('Update coming', `Version ${release.version} is being published. Please check again in a few minutes.`);
      return;
    }
    promptDownload(release);
  } catch {
    Alert.alert('Update check', installedChannel() === 'beta' ? 'No beta release information is available right now. This test build never falls back to the production app.' : 'Could not reach the update server. Please try again later.');
  }
}
