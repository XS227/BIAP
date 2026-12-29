// Pure update decision logic (no React Native imports, so it can be tested with node).
// Two independent channels: "production" (the public app) and "beta" (the SMB test build). A build only ever compares itself with the manifest of its OWN channel,
// and an update is offered only when the published version is strictly newer: an installed build that is equal or ahead is never asked to "update" (no downgrade).

export type Channel = 'production' | 'beta';

export type ReleaseInfo = {
  version: string;
  versionCode?: number | null;
  channel?: string | null;
  changes?: string[];
  apkUrl?: string | null;
  apkAvailable?: boolean;
};

export const BETA_LABEL = 'BIAP Global – SMB Beta';

export function channelOf(value: unknown): Channel {
  return value === 'beta' ? 'beta' : 'production';
}

export function isNewer(latest: string, current: string): boolean {
  const a = latest.split('.').map((p) => Number.parseInt(p, 10) || 0);
  const b = current.split('.').map((p) => Number.parseInt(p, 10) || 0);
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) > (b[i] || 0);
  }
  return false;
}

/** The manifest must belong to the channel this build follows; a manifest naming another channel is ignored (never compared). */
export function releaseMatchesChannel(release: ReleaseInfo, channel: Channel): boolean {
  if (channel === 'beta') return release.channel === 'beta';
  return release.channel == null || release.channel === 'production';
}

export function updateAvailable(release: ReleaseInfo, installed: { version: string; versionCode: number | null; channel: Channel }): boolean {
  if (!releaseMatchesChannel(release, installed.channel)) return false;
  if (typeof release.versionCode === 'number' && installed.versionCode !== null) return release.versionCode > installed.versionCode;
  return isNewer(release.version, installed.version);
}

/** Query string for the manifest request: production keeps the original URL unchanged. */
export function releasePath(channel: Channel): string {
  return channel === 'beta' ? '/app/release?channel=beta' : '/app/release';
}

export function channelTitle(channel: Channel): string {
  return channel === 'beta' ? BETA_LABEL : 'BIAP Global';
}
