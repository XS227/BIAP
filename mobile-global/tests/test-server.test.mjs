import test from 'node:test';
import assert from 'node:assert/strict';
import { deriveFinBase, shouldAttachKey, withKeyHeader, cleanKey, gatewayFailure } from '../src/lib/test-server.ts';

test('FIN base follows the test address and never points at production', () => {
  assert.equal(deriveFinBase('https://t.example/stg2-abc/'), 'https://t.example/stg2-abc/fin');
  assert.ok(!deriveFinBase('https://t.example/x').includes('biap.dadashi.no/api'));
});
test('the access key is attached only to the test server address', () => {
  const base = 'https://t.example/stg2-abc';
  assert.equal(shouldAttachKey(`${base}/health`, base, 'k'.repeat(20)), true);
  assert.equal(shouldAttachKey(`${base}/fin/auth/login`, base, 'k'.repeat(20)), true);
  assert.equal(shouldAttachKey('https://other.example/health', base, 'k'.repeat(20)), false);
  assert.equal(shouldAttachKey(`${base}evil.example/x`, base, 'k'.repeat(20)), false);
  assert.equal(shouldAttachKey(`${base}/health`, base, ''), false);
});
test('key header merges with every HeadersInit shape without mutating the input', () => {
  const plain = { Accept: 'a' };
  assert.deepEqual(withKeyHeader(plain, 'K'), { Accept: 'a', 'X-BIAP-Test-Key': 'K' });
  assert.deepEqual(plain, { Accept: 'a' });
  assert.deepEqual(withKeyHeader([['A', 'b']], 'K'), { A: 'b', 'X-BIAP-Test-Key': 'K' });
  assert.deepEqual(withKeyHeader(new Headers({ x: '1' }), 'K'), { x: '1', 'X-BIAP-Test-Key': 'K' });
  assert.deepEqual(withKeyHeader(undefined, 'K'), { 'X-BIAP-Test-Key': 'K' });
});
test('only a plausible key is stored', () => {
  assert.equal(cleanKey(' 0123456789abcdef0123 '), '0123456789abcdef0123');
  assert.equal(cleanKey('https://x.example/path'), '');
  assert.equal(cleanKey('short'), '');
});
test('gateway replies without JSON are explained, API JSON errors are left to the account messages', () => {
  assert.match(gatewayFailure(401, 'text/html') || '', /access key/);
  assert.match(gatewayFailure(401, null) || '', /not your account password/);
  assert.equal(gatewayFailure(401, 'application/json'), null);
  assert.equal(gatewayFailure(400, 'application/json; charset=utf-8'), null);
  assert.match(gatewayFailure(404, 'text/html') || '', /address/);
  assert.match(gatewayFailure(410, 'text/html') || '', /expired/);
  assert.match(gatewayFailure(502, 'text/html') || '', /unavailable/);
  assert.equal(gatewayFailure(200, 'text/html'), null);
});
