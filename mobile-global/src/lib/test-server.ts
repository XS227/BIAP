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

/**
 * A reply that did not come from the account API itself (no JSON body) means the gateway answered, not the account service.
 * Returns a message to show, or null when the body is the API's own JSON (then the normal account error applies).
 * This keeps a missing/wrong test key from being shown as "wrong password" or "could not connect".
 */
export function gatewayFailure(status: number, contentType: string | null | undefined): string | null {
  if (/json/i.test(String(contentType || ''))) return null;
  if (status === 401 || status === 403) return 'The test server refused the request: the access key is missing or wrong. Open "Test server" below, type the access key (not your account password) and tap Save.';
  if (status === 404) return 'The test server address is wrong or no longer valid. Open "Test server" below and check the address.';
  if (status === 410) return 'This test link has expired. Ask for a new test build or address.';
  if (status === 429) return 'Too many requests. Wait a minute and try again.';
  if (status >= 500) return `The test server is temporarily unavailable (HTTP ${status}). Try again shortly.`;
  return null;
}
