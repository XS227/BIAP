import test from 'node:test';
import assert from 'node:assert/strict';
import { classifyFailure, isTransportFailure, failureMessage, maskBase } from '../src/lib/net-failure.ts';

test('the Android handshake failure is classified as a TLS/connection problem, not a data problem', () => {
  const k = classifyFailure(new Error('javax.net.ssl.SSLHandshakeException: Connection closed by peer'));
  assert.equal(k, 'tls'); assert.equal(isTransportFailure(k), true);
  assert.match(failureMessage(k), /not missing company data/);
});
test('timeouts, offline and DNS failures are transport failures', () => {
  assert.equal(classifyFailure(new Error('x'), 'CLIENT_TIMEOUT'), 'timeout');
  assert.equal(classifyFailure(new Error('Network request failed')), 'offline');
  assert.equal(classifyFailure(new Error('Unable to resolve host "api"')), 'offline');
  for (const k of ['timeout', 'offline', 'tls']) assert.equal(isTransportFailure(k), true);
});
test('HTTP answers are never transport failures (the server answered)', () => {
  assert.equal(classifyFailure(new Error('x'), 'HTTP_404'), 'http');
  assert.equal(classifyFailure(new Error('x'), 'HTTP_503'), 'server');
  assert.equal(classifyFailure(new Error('x'), 'SCAN_BUSY'), 'server');
  assert.equal(isTransportFailure('http'), false); assert.equal(isTransportFailure('server'), false);
});
test('NETWORK_ERROR with TLS text becomes tls; without it offline', () => {
  assert.equal(classifyFailure(new Error('Connection problem: SSL handshake aborted'), 'NETWORK_ERROR'), 'tls');
  assert.equal(classifyFailure(new Error('Connection problem: fetch failed'), 'NETWORK_ERROR'), 'offline');
});
test('no message tells the user to upload private data for a connection failure', () => {
  for (const k of ['tls', 'timeout', 'offline', 'server']) assert.doesNotMatch(failureMessage(k), /upload|private data|connect (your|private|required) data/i);
});
test('the server address is shown without its secret path', () => {
  assert.equal(maskBase('https://biap.dadashi.no:38447/stg-abcdef0123456789abcdef01'), 'https://biap.dadashi.no:38447/…(28 hidden characters)');
  assert.equal(maskBase('https://biap.dadashi.no/global-api'), 'https://biap.dadashi.no/global-api');
  assert.equal(maskBase(''), '(not set)');
});
