import AsyncStorage from '@react-native-async-storage/async-storage';
import { cleanBase } from '@/lib/smb-format';

/** Test builds only (EXPO_PUBLIC_SMB_TEST_BUILD=1, set by the "smb-test" EAS profile): the My Company screens can talk to a separate test backend.
 *  Address and test token are typed on the phone once and kept in the app's private storage; they are never part of the APK. Normal builds ignore all of this. */
export const SMB_TEST_BUILD = process.env.EXPO_PUBLIC_SMB_TEST_BUILD === '1';
const K_BASE = 'smbTestBase';
const K_TOKEN = 'smbTestToken';

export type SmbTestServer = { base: string; token: string };

export async function getSmbTestServer(): Promise<SmbTestServer | null> {
  if (!SMB_TEST_BUILD) return null;
  const [[, base], [, token]] = await AsyncStorage.multiGet([K_BASE, K_TOKEN]);
  return base && token ? { base, token } : null;
}
export async function setSmbTestServer(baseRaw: string, token: string): Promise<boolean> {
  const base = cleanBase(baseRaw);
  if (!SMB_TEST_BUILD || !base || token.trim().length < 20) return false;
  await AsyncStorage.multiSet([[K_BASE, base], [K_TOKEN, token.trim()]]);
  return true;
}
export async function clearSmbTestServer(): Promise<void> { await AsyncStorage.multiRemove([K_BASE, K_TOKEN]); }
