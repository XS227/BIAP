// One display-rounding rule for every SMB figure in the app (mirrors analysis/global_markets/smb/rounding.py).
// The engine stores full precision; a value is rounded ONCE, here, half away from zero, from the stored number. Float noise (7.6499999999999995 = 0.0765 * 100)
// is removed first (14 significant digits) so that a tie is a tie. No second rounding of an already rounded figure.

/** Round half away from zero to `d` decimals (decimal arithmetic through the number's own digits, not binary multiplication). */
export function roundHalfUp(v: number, d = 1): number {
  if (!Number.isFinite(v)) return v;
  const x = Number(v.toPrecision(14));
  const a = Math.abs(x);
  if (a === 0) return 0;
  if (a < 1e-6 || a >= 1e15) return Math.sign(x) * Math.round(a * 10 ** d) / 10 ** d;
  const shifted = Math.round(Number(`${a}e${d}`));
  return Math.sign(x) * Number(`${shifted}e-${d}`);
}

/** Fixed-decimal text after half-up rounding ("7.65" -> "7.7" with d = 1, "-7.65" -> "-7.7"). */
export function fx(v: number, d = 1): string {
  const r = roundHalfUp(v, d);
  return (Object.is(r, -0) ? 0 : r).toFixed(d);
}
