// Pure helpers for the test-build server settings (no React Native imports, so node can test them).

/** In a test build the account/Kiasha (FIN) service lives under the same test address, at /fin. It must never fall back to production. */
export function deriveFinBase(globalBase: string): string {
  return `${String(globalBase || '').replace(/\/+$/, '')}/fin`;
}

/** The access key is only ever sent to the test server's own address, never to another host. */
export function shouldAttachKey(url: string, base: string, key: string): boolean {
  if (!key || !base || typeof url !== 'string') return false;
  return url === base || url.startsWith(`${base}/`) || url.startsWith(`${base}?`);
}

/** Add the key header to any HeadersInit shape without mutating the caller's object. */
export function withKeyHeader(init: unknown, key: string): Record<string, string> {
  const out: Record<string, string> = {};
  const h = init as any;
  if (h && typeof h.forEach === 'function' && !Array.isArray(h)) h.forEach((v: string, k: string) => { out[k] = v; });
  else if (Array.isArray(h)) for (const [k, v] of h) out[String(k)] = String(v);
  else if (h && typeof h === 'object') for (const k of Object.keys(h)) out[k] = String(h[k]);
  out['X-BIAP-Test-Key'] = key;
  return out;
}

/** Accept only a plausible key (hex/alnum, 16..128 chars) so a pasted address or sentence is not stored as a key. */
export function cleanKey(raw: string): string {
  const k = String(raw || '').trim();
  return /^[A-Za-z0-9_-]{16,128}$/.test(k) ? k : '';
}
