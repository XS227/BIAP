import test from 'node:test';
import assert from 'node:assert/strict';
import { updateAvailable, releasePath, channelOf, channelTitle, isNewer, BETA_LABEL } from '../src/lib/update-logic.ts';

const beta = { version: '0.3.33', versionCode: 36, channel: 'beta' };
const prod = { version: '0.3.28', versionCode: 31, channel: 'production' };

test('beta build follows the beta channel: installed 0.3.33 vs latest beta 0.3.33 is up to date', () => {
  assert.equal(updateAvailable({ version: '0.3.33', versionCode: 36, channel: 'beta' }, beta), false);
  assert.equal(updateAvailable({ version: '0.3.34', versionCode: 37, channel: 'beta' }, beta), true);
});
test('a production manifest is never compared by a beta build (no 0.3.33 vs 0.3.28 mismatch, no downgrade)', () => {
  assert.equal(updateAvailable({ version: '0.3.28', versionCode: 31, channel: 'production' }, beta), false);
  assert.equal(updateAvailable({ version: '0.3.99', versionCode: 99 }, beta), false);
});
test('a beta manifest is never offered to the production app', () => {
  assert.equal(updateAvailable({ version: '0.3.40', versionCode: 90, channel: 'beta' }, { ...prod, channel: 'production' }), false);
});
test('production logic unchanged: newer offered, equal/older not', () => {
  const inst = { version: '0.3.27', versionCode: 30, channel: 'production' };
  assert.equal(updateAvailable({ version: '0.3.28', versionCode: 31 }, inst), true);
  assert.equal(updateAvailable({ version: '0.3.28', versionCode: 31 }, { ...inst, version: '0.3.28', versionCode: 31 }), false);
  assert.equal(updateAvailable({ version: '0.3.27', versionCode: 30 }, { ...inst, version: '0.3.28', versionCode: 31 }), false);
  assert.equal(updateAvailable({ version: '0.3.28' }, { version: '0.3.27', versionCode: null, channel: 'production' }), true);
  assert.equal(isNewer('0.3.10', '0.3.9'), true);
});
test('paths, channels and label', () => {
  assert.equal(releasePath('production'), '/app/release');
  assert.equal(releasePath('beta'), '/app/release?channel=beta');
  assert.equal(channelOf('beta'), 'beta');
  assert.equal(channelOf(undefined), 'production');
  assert.equal(channelTitle('beta'), BETA_LABEL);
  assert.equal(BETA_LABEL, 'BIAP Global – SMB Beta');
});
