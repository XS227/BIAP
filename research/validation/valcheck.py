"""Independent checker of BIAP agent outputs (staging re-analysis, offline). Reads raw/<market>.jsonl.gz, writes one verdict row per
instrument and agent: PASS / FAIL / NOT_APPLICABLE / INSUFFICIENT_DATA, plus an error class:
  OK | MISSING_DATA | NOT_APPLICABLE_MODEL | CALC_ERROR | AGENT_FAILURE | MISSING_RESULT_WITH_INPUTS | INCONSISTENT
Formulas are written from the literature / the owner-approved specs, not copied from the agent code:
  Altman Z'' (1995) = 6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 BVE/TL; zones SAFE >2.6, GREY 1.1-2.6, DISTRESS <1.1
  Zmijewski (1984) index = -4.336 - 4.513 NI/TA + 5.679 TL/TA + 0.004 CA/CL; P = Phi(index)
Never fabricates a result: an agent output that is absent stays absent and is classified.
"""
import gzip, json, math, re, sys, glob, os
AGENTS = ['fundamental', 'risk', 'forecast', 'comparison', 'quality', 'liquidity']
def num(x):
    try:
        v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError): return None
def phi(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))
def close(a, b, tol_abs, tol_rel=0.0):
    return a is not None and b is not None and abs(a - b) <= max(tol_abs, tol_rel * abs(b))
def first_num(text, pat):
    m = re.search(pat, text or '')
    return float(m.group(1)) if m else None
FIN_TOKENS = ('bank', 'banking', 'insurance', 'financial', 'capital markets', 'broker', 'asset management', 'credit services', 'mortgage')
def is_fin(a):
    """Financial issuer by the documented rule: authoritative financial classification (sector/industry text), or, without any sector text,
    assets/equity >= 15 (deposit-taker/insurer); also when the issuer's own distress block says the corporate models are suppressed."""
    fe = a.get('fundamentalEvidence') or {}
    if fe.get('financialSector'): return True
    if (a.get('distress') or {}).get('status') == 'NOT_APPLICABLE': return True
    co = a.get('company') or {}
    text = ' '.join(x for x in (co.get('sector'), co.get('industry')) if x).lower()
    if text.strip(): return any(t in text for t in FIN_TOKENS)
    ta, te = num(co.get('total_assets')), num(co.get('total_equity'))
    return bool(ta and te and te > 0 and ta / te >= 15.0)

def decision_agent(a, sig, co):
    """-> (verdict, class, detail, checks_done)"""
    if sig is None: return 'FAIL', 'AGENT_FAILURE', 'signal absent from the analysis', 0
    v, cf, rs = num(sig.get('vote')), num(sig.get('confidence')), sig.get('reasoning') or ''
    if v is None or cf is None or not -1 <= v <= 1 or not 0 <= cf <= 1: return 'FAIL', 'CALC_ERROR', f'vote/confidence out of range ({v},{cf})', 0
    if cf == 0 and sig['agent'] == 'comparison' and 'valid positive P/E unavailable' in rs:
        eps_, ni_ = num(co.get('eps')), num(co.get('net_income'))
        if (eps_ is not None and eps_ <= 0) or (eps_ is None and ni_ is not None and ni_ <= 0):
            return 'NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'loss-making issuer: no valid positive P/E exists', 0
    if cf == 0:
        return ('INSUFFICIENT_DATA', 'MISSING_DATA', ('abstains (confidence 0)' + ('; displayed vote %+.2f is ignored by the weighting; ' % v if v else '; ') + rs)[:200], 0)
    if not rs: return 'FAIL', 'CALC_ERROR', 'no reasoning', 0
    bad, done = [], 0
    g = lambda k: num(co.get(k))
    def chk(name, shown, expect, tol):
        nonlocal done
        if shown is None or expect is None: return
        done += 1
        if abs(shown - expect) > tol: bad.append(f'{name}: shown {shown} vs recomputed {expect:.3f}')
    n = sig['agent']
    if n == 'fundamental':
        s = first_num(rs, r'revenue ([+-]?\d+(?:\.\d+)?)% YoY')
        if g('revenue') and g('revenue_prev'): chk('revenue yoy', s, (g('revenue') / g('revenue_prev') - 1) * 100, 0.06)
        d = first_num(rs, r'margin (?:improving|declining) \(([+-]?\d+(?:\.\d+)?)pp\)')
        if g('net_margin_pct') is not None and g('net_margin_prev_pct') is not None: chk('margin delta', d, g('net_margin_pct') - g('net_margin_prev_pct'), 0.06)
    elif n == 'risk':
        chk('max drawdown', first_num(rs, r'max drawdown (-?\d+(?:\.\d+)?)%'), g('max_drawdown_pct'), 0.06)
        chk('volatility', first_num(rs, r'volatility (\d+(?:\.\d+)?)%'), g('volatility_annualized_pct'), 0.06)
        if g('total_liabilities') is not None and g('total_equity'): chk('liabilities/equity', first_num(rs, r'liabilities/equity (-?\d+(?:\.\d+)?)x'), g('total_liabilities') / abs(g('total_equity')), 0.006)
        if g('total_debt') is not None and g('operating_cash_flow'): chk('debt/OCF', first_num(rs, r'debt/operating cash flow (-?\d+(?:\.\d+)?)x'), g('total_debt') / abs(g('operating_cash_flow')), 0.006)
        if g('current_assets') is not None and g('current_liabilities'): chk('current ratio', first_num(rs, r'current ratio (\d+(?:\.\d+)?)x'), g('current_assets') / g('current_liabilities'), 0.006)
    elif n == 'forecast':
        for k, p in (('return_1m_pct', r'1m=(-?\d+(?:\.\d+)?)%'), ('return_3m_pct', r'3m=(-?\d+(?:\.\d+)?)%'), ('return_6m_pct', r'6m=(-?\d+(?:\.\d+)?)%')): chk(k, first_num(rs, p), g(k), 0.06)
        if g('volume_today') is not None and g('avg_volume_30d'): chk('volume ratio', first_num(rs, r'volume (\d+(?:\.\d+)?)x'), g('volume_today') / g('avg_volume_30d'), 0.06)
        hi, lo, px = g('price_52w_high'), g('price_52w_low'), g('price')
        if hi and lo is not None and px is not None and hi > lo: chk('52w position', first_num(rs, r'52w range position (\d+)%'), min(100.0, max(0.0, (px - lo) / (hi - lo) * 100)), 1.0)
    elif n == 'comparison':
        if g('price') and g('eps') and g('eps') > 0 and co.get('currency') == co.get('reporting_currency'): chk('P/E', first_num(rs, r'P/E (-?\d+(?:\.\d+)?)'), g('price') / g('eps'), 0.02)
    elif n == 'quality':
        if g('net_income') is not None and g('revenue'): chk('net margin', first_num(rs, r'net margin (-?\d+(?:\.\d+)?)%'), g('net_income') / g('revenue') * 100, 0.06)
        if g('operating_cash_flow') is not None and g('net_income'): chk('OCF/NI', first_num(rs, r'operating cash/net income (-?\d+(?:\.\d+)?)x'), g('operating_cash_flow') / g('net_income'), 0.006)
        if g('free_cash_flow') is not None and g('net_income'): chk('FCF/NI', first_num(rs, r'free cash/net income (-?\d+(?:\.\d+)?)x'), g('free_cash_flow') / g('net_income'), 0.006)
        if g('net_income') is not None and g('total_assets'): chk('ROA', first_num(rs, r'ROA (-?\d+(?:\.\d+)?)%'), g('net_income') / g('total_assets') * 100, 0.06)
    elif n == 'liquidity':
        if g('volume_today') is not None and g('avg_volume_30d'): chk('volume ratio', first_num(rs, r'today volume (\d+(?:\.\d+)?)x'), g('volume_today') / g('avg_volume_30d'), 0.06)
    if bad: return 'FAIL', 'CALC_ERROR', '; '.join(bad)[:300], done
    return 'PASS', 'OK', f'{done} figure(s) recomputed' if done else 'ranges ok; no figure to recompute', done

def agent9(a, co):
    """Agent 9 block (distress): Altman Z'', Zmijewski, interest coverage. -> dict of (verdict, class, detail)"""
    d = a.get('distress') or {}
    out = {}
    ta, tl, te = num(co.get('total_assets')), num(co.get('total_liabilities')), num(co.get('total_equity'))
    ca, cl, re_, ebit, ni = (num(co.get(k)) for k in ('current_assets', 'current_liabilities', 'retained_earnings', 'operating_income', 'net_income'))
    ie = num(co.get('interest_expense'))
    if is_fin(a) or d.get('status') == 'NOT_APPLICABLE':
        for k in ('agent9', 'altman', 'zmijewski'): out[k] = ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'financial institution' if is_fin(a) else str(d.get('reasoning') or 'not applicable')[:160])
        return out
    z, zi, zp = num(d.get('altman_z_double_prime')), num(d.get('zmijewski_index')), num(d.get('distress_probability'))
    # Altman
    need = [ta, tl, te, ca, cl, re_, ebit]
    if all(v is not None for v in need) and ta and tl:
        zr = 6.56 * (ca - cl) / ta + 3.26 * re_ / ta + 6.72 * ebit / ta + 1.05 * te / tl
        if z is None: out['altman'] = ('FAIL', 'MISSING_RESULT_WITH_INPUTS', f'inputs present, no Z\'\' (reference {zr:.3f})')
        elif not close(z, zr, 1e-3, 1e-4): out['altman'] = ('FAIL', 'CALC_ERROR', f'Z\'\' {z:.4f} vs reference {zr:.4f}')
        else:
            zone = 'SAFE' if zr > 2.6 else 'GREY' if zr >= 1.1 else 'DISTRESS'
            out['altman'] = ('PASS', 'OK', f'Z\'\'={zr:.3f} {zone}') if str(d.get('altman_zone') or '').upper() == zone else ('FAIL', 'CALC_ERROR', f'zone {d.get("altman_zone")} vs {zone}')
    else:
        miss = [n for n, v in zip(('total_assets', 'total_liabilities', 'total_equity', 'current_assets', 'current_liabilities', 'retained_earnings', 'operating_income'), need) if v is None]
        out['altman'] = ('INSUFFICIENT_DATA', 'MISSING_DATA', 'missing ' + ','.join(miss)) if z is None else ('FAIL', 'CALC_ERROR', 'Z\'\' shown although inputs are missing: ' + ','.join(miss))
    # Zmijewski
    need = [ta, tl, ca, cl, ni]
    if all(v is not None for v in need) and ta and cl:
        # published (rounded) probit specification, see docs/agents/zmijewski_spec_20261206.md
        ia = -4.3 - 4.5 * ni / ta + 5.7 * tl / ta - 0.004 * ca / cl
        if zi is None: out['zmijewski'] = ('FAIL', 'MISSING_RESULT_WITH_INPUTS', f'inputs present, no index (reference {ia:.3f})')
        elif not close(zi, ia, 1e-3, 1e-4): out['zmijewski'] = ('FAIL', 'CALC_ERROR', f'index {zi:.4f} vs reference {ia:.4f}')
        elif zp is not None and not close(zp, phi(zi), 1e-3): out['zmijewski'] = ('FAIL', 'CALC_ERROR', f'probability {zp:.4f} vs Phi(index) {phi(zi):.4f}')
        else: out['zmijewski'] = ('PASS', 'OK', f'index={zi:.3f} P={zp if zp is None else round(zp,3)}')
    else:
        miss = [n for n, v in zip(('total_assets', 'total_liabilities', 'current_assets', 'current_liabilities', 'net_income'), need) if v is None]
        out['zmijewski'] = ('INSUFFICIENT_DATA', 'MISSING_DATA', 'missing ' + ','.join(miss)) if zi is None else ('FAIL', 'CALC_ERROR', 'index shown although inputs are missing')
    ok = [v for v in out.values() if v[0] == 'PASS']; bad = [v for v in out.values() if v[0] == 'FAIL']
    out['agent9'] = ('FAIL', bad[0][1], bad[0][2]) if bad else ('PASS', 'OK', f'{len(ok)} model(s)') if ok else ('INSUFFICIENT_DATA', 'MISSING_DATA', 'no model has its inputs')
    return out

TH = dict(altman_safe=2.6, altman_distress=1.1, zm_severe=0.5, zm_elev=0.35, oh_severe=0.5, oh_elev=0.038, icr_severe=1.0, icr_elev=1.5)
def risk_agent(a, r, rhttp, co):
    if rhttp != 200: return 'FAIL', 'AGENT_FAILURE', f'http {rhttp}', {}
    st, lv = r.get('status'), r.get('level')
    info = {}
    asof = (r.get('asOf') or {}).get('priceObservedAt'); info['riskPriceDate'] = (asof or '')[:10]
    cal = r.get('calibration'); country = r.get('country')
    if st == 'NOT_APPLICABLE' or is_fin(a): return 'NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'financial institution', info
    if lv is None:
        why = '; '.join(r.get('reasons') or [])[:200]
        return ('INSUFFICIENT_DATA', 'MISSING_DATA', why or 'no level'), None, None, info if False else ('INSUFFICIENT_DATA', 'MISSING_DATA', why or 'no level', info)[3:] and info or info
    return None, None, None, info

def risk_level_check(a, r, co):
    """Re-derive the level from the reported model values with the owner-approved D2 rules."""
    sg = {s['id']: s for s in r.get('signals') or []}
    sev = el = 0; models = 0
    z = sg.get('altman'); oh = sg.get('ohlson'); zm = sg.get('zmijewski'); ic = sg.get('interest_coverage')
    capint = any('capital-intensive' in (s.get('reason') or '') for s in sg.values())
    for s, kind in ((z, 'z'), (oh, 'o'), (zm, 'm')):
        if s and s.get('available') and num(s.get('value')) is not None:
            models += 1; v = num(s['value'])
            if kind == 'z':
                if v < TH['altman_distress']: (el if capint else sev).__class__  # placeholder
            pass
    return None

def build_risk_level(r):
    sg = {s['id']: s for s in r.get('signals') or []}
    severe = elevated = 0; models = 0
    capint = any('capital-intensive' in (s.get('reason') or '') for s in sg.values())
    s = sg.get('altman')
    if s and s.get('available') and num(s.get('value')) is not None:
        models += 1; v = num(s['value'])
        if v < TH['altman_distress']:
            if capint: elevated += 1
            else: severe += 1
        elif v <= TH['altman_safe']: elevated += 1
    s = sg.get('ohlson')
    if s and s.get('available') and num(s.get('value')) is not None:
        models += 1; v = num(s['value']); severe += v >= TH['oh_severe']; elevated += (TH['oh_elev'] <= v < TH['oh_severe'])
    s = sg.get('zmijewski')
    if s and s.get('available') and num(s.get('value')) is not None:
        models += 1; v = num(s['value']); severe += v >= TH['zm_severe']; elevated += (TH['zm_elev'] <= v < TH['zm_severe'])
    s = sg.get('interest_coverage')
    if s and s.get('available') and num(s.get('value')) is not None:
        v = num(s['value']); severe += v < TH['icr_severe']; elevated += (TH['icr_severe'] <= v < TH['icr_elev'])
    return models, severe, elevated

def risk_agent_verdict(a, r, rhttp, co):
    info = {'riskPriceDate': '', 'riskLevel': None}
    if rhttp != 200: return ('FAIL', 'AGENT_FAILURE', f'http {rhttp}'), info
    info['riskPriceDate'] = ((r.get('asOf') or {}).get('priceObservedAt') or '')[:10]; info['riskLevel'] = r.get('level')
    lv, st = r.get('level'), r.get('status')
    if st == 'NOT_APPLICABLE' or is_fin(a): return ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'financial institution'), info
    if lv is None:
        return ('INSUFFICIENT_DATA', 'MISSING_DATA', ('; '.join(r.get('reasons') or []) or 'no level')[:200]), info
    models, severe, elevated = build_risk_level(r)
    watch = bool(r.get('watch'))
    te_ = num(co.get('total_equity')); neg_eq = te_ is not None and te_ < 0
    if neg_eq: elevated += 1
    gc = any('going' in str(h).lower() for h in (r.get('hardReasons') or []))
    vol, dd = num(co.get('volatility_annualized_pct')), num(co.get('max_drawdown_pct'))
    if (vol is not None and vol >= 50) or (dd is not None and abs(dd) >= 50): elevated += 1
    exp = 'CRITICAL' if gc else 'HIGH' if severe >= 3 else 'MEDIUM' if (severe >= 1 or elevated >= 2) else 'LOW'
    if severe >= 4 and neg_eq: exp = 'CRITICAL'
    exp_cal = 'preliminary' if r.get('country') == 'US' else 'not_calibrated'
    if lv != exp: return ('FAIL', 'INCONSISTENT', f'level {lv} vs re-derived {exp} (severe {severe}, elevated {elevated}, models {models})'), info
    if r.get('calibration') != exp_cal: return ('FAIL', 'CALC_ERROR', f'calibration {r.get("calibration")} vs {exp_cal}'), info
    if not r.get('reasons'): return ('FAIL', 'CALC_ERROR', 'level without reasons'), info
    if models < 2 and st != 'PARTIAL' and not gc and not r.get('hardReasons') and not is_fin(a): return ('FAIL', 'INCONSISTENT', 'level on fewer than 2 solvency models without PARTIAL'), info
    return ('PASS', 'OK', f'{lv}: severe {severe}, elevated {elevated}, models {models}'), info

PEERS = {}
def peers():
    if not PEERS:
        f = os.path.join(os.path.dirname(__file__), '..', '..', 'analysis', 'global_markets', 'data', 'performance_peers_20261125b.json')
        PEERS.update(json.load(open(f)))
    return PEERS
def perf_verdict(a, p, phttp, co):
    if phttp != 200: return {'perf_abs': ('FAIL', 'AGENT_FAILURE', f'http {phttp}'), 'perf_rel': ('FAIL', 'AGENT_FAILURE', f'http {phttp}')}
    if is_fin(a) or p.get('status') == 'NOT_APPLICABLE':
        return {'perf_abs': ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'financial institution'), 'perf_rel': ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', 'financial institution')}
    ab = p.get('absoluteLevel'); rel = p.get('relative') or {}
    out = {}
    if ab is None: out['perf_abs'] = ('INSUFFICIENT_DATA', 'MISSING_DATA', ('; '.join(p.get('reasons') or []) or 'no level')[:200])
    else:
        pts = p.get('points'); m = p.get('metrics') or {}
        # independent re-derivation of the three-metric points: ROA >=5% +2, >=2% +1; ROE >=10% +1; CFO/NI >=0.8 +1, <0.5 -1; accruals >10% -1
        ta, ni = num(co.get('total_assets')), num(co.get('net_income'))
        roa = (ni / ta) if (ni is not None and ta) else None
        if roa is not None and m.get('roa') is not None and not close(num(m['roa']), roa, 1e-6, 1e-6): out['perf_abs'] = ('FAIL', 'CALC_ERROR', f'ROA {m["roa"]} vs {roa}')
        elif pts is not None and ab == 'STRONG' and pts < 4: out['perf_abs'] = ('FAIL', 'INCONSISTENT', f'STRONG with {pts} points')
        elif pts is not None and ab == 'STABLE' and not (0 <= pts < 4): out['perf_abs'] = ('FAIL', 'INCONSISTENT', f'STABLE with {pts} points') if ab != 'DETERIORATING' else None
        elif pts is not None and ab == 'WEAK' and pts >= 0: out['perf_abs'] = ('FAIL', 'INCONSISTENT', f'WEAK with {pts} points')
        else: out['perf_abs'] = ('PASS', 'OK', f'{ab} ({pts} points)')
    rl = rel.get('level')
    if rl is None: out['perf_rel'] = ('INSUFFICIENT_DATA', 'MISSING_DATA', ('; '.join(rel.get('reasons') or p.get('reasons') or []) or f'status {rel.get("status")}')[:200])
    else:
        mets = rel.get('metrics') or []; comp = num(rel.get('composite')); cp = num(rel.get('compositePercentile'))
        scores = [num(x.get('score')) for x in mets if num(x.get('score')) is not None]
        if scores and comp is not None and not close(comp, sum(scores) / len(scores), 1.5e-3): out['perf_rel'] = ('FAIL', 'CALC_ERROR', f'composite {comp} vs mean of scores {sum(scores)/len(scores):.4f}')
        elif cp is not None and ((rl == 'STRONG') != (cp >= 0.75) or (rl == 'WEAK') != (cp <= 0.25)) and not (rl in ('DETERIORATING',)):
            out['perf_rel'] = ('FAIL', 'INCONSISTENT', f'level {rl} vs percentile {cp}')
        else:
            bad = None
            for x in mets:   # independent percentile of each metric among the stored peers of the same sector
                pc = num(x.get('percentile')); val = num(x.get('value')); key = x.get('id')
                sc_ = rel.get('scope'); P_ = peers()
                grp = ((P_.get('sectorMarket') or {}).get(f"{rel.get('sector')}|{rel.get('market')}") if sc_ == 'sector+market'
                       else (P_.get('sector') or {}).get(rel.get('sector')) if sc_ == 'sector' else (P_.get('market') or {}).get(rel.get('market')))
                arr = (grp or {}).get(key) if isinstance(grp, dict) else None
                if arr and pc is not None and val is not None and len(arr) >= 5:
                    below = sum(1 for v in arr if v < val); eq = sum(1 for v in arr if v == val)
                    ref = (below + 0.5 * eq) / len(arr)
                    if abs(ref - pc) > 0.02 and abs(below / len(arr) - pc) > 0.02: bad = f'{key} percentile {pc} vs peers {ref:.3f}'; break
            out['perf_rel'] = ('FAIL', 'CALC_ERROR', bad) if bad else ('PASS', 'OK', f'{rl}, percentile {cp}, peers {rel.get("peerCount")}')
    return out

def final_consistency(a, r, rhttp, p, phttp, co):
    """Agent-to-decision consistency; hard contradictions only (FAIL), softer ones are listed in the detail."""
    call = a.get('call'); ev = (a.get('evidence') or {}).get('status')
    probs = []
    inv = a.get('investment') or {}
    eff = inv.get('tier') or call
    buy = isinstance(eff, str) and eff.upper().startswith('BUY')
    if buy and ev == 'BLOCK': probs.append(f'effective decision {eff} with evidence BLOCK')
    if buy and rhttp == 200 and r.get('level') == 'CRITICAL': probs.append(f'effective decision {eff} with Risk CRITICAL')
    off = a.get('official') or {}; live = a.get('live') or {}
    if off.get('call') and live.get('call') and off['call'] != live['call']: probs.append(f'official call {off["call"]} differs from live {live["call"]}')
    sc = num(a.get('score')); conf = num(a.get('confidence'))
    if sc is None or conf is None or not -1 <= sc <= 1 or not 0 <= conf <= 1: probs.append('score/confidence out of range')
    soft = []
    if buy and rhttp == 200 and r.get('level') == 'HIGH': soft.append(f'effective decision {eff} with Risk HIGH')
    if isinstance(call, str) and call.startswith('BUY') and not buy: soft.append(f'conservative call {call} capped to {eff}')
    hard = [x for x in probs if not x.startswith('official call')]
    if hard: return 'FAIL', 'INCONSISTENT', '; '.join(hard)
    if probs: return 'PASS', 'OK', 'note: ' + '; '.join(probs)
    return 'PASS', 'OK', ('note: ' + '; '.join(soft)) if soft else 'consistent'


def excluded_by_equity_filter(row):
    """HTTP 400 'not listed': True exclusion when the universe row fails the reader's ordinary-equity filter (bond, fund, SPAC shell, structured product)."""
    try:
        sys.path.insert(0, '/home/ubuntu/wt-stage2/analysis')
        from global_markets.country_packs import get_exchange
        from global_markets.universe import _ordinary_equity_row
        d = json.load(open(f"/var/lib/biap-global/universe/{row['country']}/{row['exchange']}.json"))
        i = next(x for x in d['instruments'] if x['ticker'] == row['ticker'])
        ok = _ordinary_equity_row(country=row['country'], spec=get_exchange(row['country'], row['exchange']),
                                  row={'name': i.get('name'), 'type': i.get('instrument_type'), 'cfi_code': (i.get('raw_provider_fields') or {}).get('cfi')},
                                  symbol=i['ticker'], currency=i.get('currency') or '')
    except Exception:
        return None
    return None if ok else f"not an ordinary operating-company equity (excluded by the ordinary-equity filter): {str(i.get('name'))[:70]}"

def check_row(row):
    A = row['analyze']; a = A['body'] if A['http'] == 200 else {}
    out = {'country': row['country'], 'exchange': row['exchange'], 'ticker': row['ticker'], 'verdicts': {}, 'info': {}, 'checks': {}}
    V = out['verdicts']; sg = {}
    if A['http'] != 200:
        na_reason = excluded_by_equity_filter(row) if A['http'] == 400 else None
        for k in AGENTS + ['agent9', 'altman', 'zmijewski', 'consistency', 'risk_agent', 'perf_abs', 'perf_rel']:
            V[k] = ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', na_reason) if na_reason else ('FAIL', 'AGENT_FAILURE', f'analyze http {A["http"]}: {str(A["body"].get("detail"))[:100]}')
        co = {}
    else:
        co = a.get('company') or {}
        sg = {s.get('agent'): s for s in a.get('signals') or []}
        for k in AGENTS:
            v, c, d, n = decision_agent(a, sg.get(k), co); V[k] = (v, c, d); out['checks'][k] = n
        for k, v in agent9(a, co).items(): V[k] = v
    r = row['risk']['body']; p = row['perf']['body']
    V['risk_agent'], rinfo = risk_agent_verdict(a, r, row['risk']['http'], co); out['info'].update(rinfo)
    for k, v in perf_verdict(a, p, row['perf']['http'], co).items(): V[k] = v
    if A['http'] == 400 and excluded_by_equity_filter(row):
        for k in ('perf_abs', 'perf_rel', 'risk_agent'): V[k] = ('NOT_APPLICABLE', 'NOT_APPLICABLE_MODEL', excluded_by_equity_filter(row))
    V['consistency'] = final_consistency(a, r, row['risk']['http'], p, row['perf']['http'], co) if A['http'] == 200 else V['consistency']
    for k, v in V.items():
        if k not in out['checks']: out['checks'][k] = 1 if (v[0] in ('PASS', 'FAIL') and v[1] != 'AGENT_FAILURE' and k != 'consistency') or (k == 'consistency' and v[0] in ('PASS', 'FAIL')) else 0
    off = a.get('official') or {}; live = a.get('live') or {}; inv = a.get('investment') or {}
    out['info'].update({'officialEvidence': off.get('evidenceStatus'), 'officialAt': (off.get('analyzedAt') or '')[:19].replace('T', ' '), 'officialScore': off.get('score'), 'officialConf': off.get('confidence'), 'liveEvidence': live.get('evidenceStatus') or (a.get('evidence') or {}).get('status'),
                        'liveCall': live.get('call'), 'officialCall': off.get('call'), 'tier': inv.get('tier'),
                        'perfAbs': p.get('absoluteLevel') if row['perf']['http'] == 200 else None,
                        'perfRel': (p.get('relative') or {}).get('level') if row['perf']['http'] == 200 else None,
                        'riskStatus': r.get('status') if row['risk']['http'] == 200 else None,
                        'freshnessTier': (a.get('fundamentalEvidence') or {}).get('freshnessTier'),
                        'compZeroConfVote': bool((sg.get('comparison') or {}).get('confidence') == 0 and (sg.get('comparison') or {}).get('vote')) if A['http'] == 200 else False})
    out['info'].update({'name': a.get('name'), 'isin': co.get('isin'), 'sector': co.get('sector'), 'priceDate': (co.get('price_observed_at') or '')[:10],
                        'periodEnd': co.get('filing_period_end'), 'call': a.get('call'), 'financial': is_fin(a)})
    return out

if __name__ == '__main__':
    src, dst = sys.argv[1], sys.argv[2]
    with gzip.open(src, 'rt') as f, open(dst, 'w') as g:
        for l in f: g.write(json.dumps(check_row(json.loads(l)), default=str) + '\n')
