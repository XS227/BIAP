/** Transport failures versus data states. A failed connection (TLS handshake, DNS, reset, timeout, offline) says nothing about the company's data,
 *  so screens must show "connection problem, retry" and never "upload your private data". Pure functions: no network, no app imports. */

export type FailureKind = 'tls' | 'timeout' | 'offline' | 'server' | 'http' | 'unknown';

const TLS = /ssl|tls|handshake|certificate|trust anchor|sslhandshakeexception|connection closed|connection reset|eof/i;
const OFFLINE = /network request failed|failed to connect|unable to resolve host|unknownhost|no address associated|offline|software caused connection abort|connection refused/i;

/** Classify a thrown value. `code` is GlobalApiError.code when present. */
export function classifyFailure(err: unknown, code?: string | null): FailureKind {
  const text = err instanceof Error ? err.message : String(err ?? '');
  const c = String(code || (err as { code?: string } | null)?.code || '');
  if (c === 'CLIENT_TIMEOUT') return 'timeout';
  if (c === 'TLS_ERROR') return 'tls';
  if (c === 'NETWORK_ERROR') return TLS.test(text) ? 'tls' : 'offline';
  if (/^HTTP_5\d\d$/.test(c) || c === 'SCAN_BUSY') return 'server';
  if (/^HTTP_\d+$/.test(c)) return 'http';
  if (TLS.test(text)) return 'tls';
  if (OFFLINE.test(text)) return 'offline';
  if (/took too long|timed out|timeout|abort/i.test(text)) return 'timeout';
  return 'unknown';
}

/** True for failures of the connection itself (not an answer from the server). */
export const isTransportFailure = (k: FailureKind) => k === 'tls' || k === 'timeout' || k === 'offline';

export function failureMessage(k: FailureKind): string {
  switch (k) {
    case 'tls': return 'A secure connection to the BIAP server could not be established. This is a network or server problem, not missing company data. Check Wi-Fi or mobile data and try again; if it keeps failing, report it with the time.';
    case 'timeout': return 'The BIAP server did not answer in time. This is a connection problem, not missing company data. Try again.';
    case 'offline': return 'The BIAP server could not be reached. Check the internet connection and try again. This is not a data problem.';
    case 'server': return 'The BIAP server reported a temporary error. Try again in a moment.';
    default: return 'The request failed.';
  }
}

/** Shows where the app talks to without exposing a secret path: host[:port] and the number of hidden path characters. */
export function maskBase(url: string): string {
  const m = /^(https?:\/\/[^/]+)(\/.*)?$/.exec((url || '').trim());
  if (!m) return '(not set)';
  const path = m[2] || '';
  return path.length > 12 ? `${m[1]}/…(${path.length - 1} hidden characters)` : `${m[1]}${path}`;
}
