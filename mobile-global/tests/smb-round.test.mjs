import test from 'node:test';
import assert from 'node:assert/strict';
import { roundHalfUp, fx } from '../src/lib/smb-round.ts';

// the same cases as analysis/tests/test_smb_final_qa.py::test_display_rounding_is_half_up_from_the_stored_value
test('half-up display rounding matches the Python engine rule', () => {
  const cases = [[7.65, 1, 7.7], [-7.65, 1, -7.7], [7.6499999999999995, 1, 7.7], [7.644999, 1, 7.6], [0.5, 0, 1], [2.675, 2, 2.68], [1.005, 2, 1.01]];
  for (const [v, d, e] of cases) assert.equal(roundHalfUp(v, d), e, `${v} @${d}`);
});
test('toFixed disagrees with the rule where the old display went wrong', () => {
  assert.equal((0.0765 * 100).toFixed(1), '7.6');            // the old display of a ratio stored as 0.0765
  assert.equal(fx(0.0765 * 100, 1), '7.7');
  assert.equal(fx(260000 / 3400000 * 100, 1), '7.6');        // the exact demo-company margin 7.647 % is 7.6 everywhere now
});
test('fx never prints a negative zero and keeps the requested decimals', () => {
  assert.equal(fx(-0.04, 1), '0.0');
  assert.equal(fx(3, 2), '3.00');
});
