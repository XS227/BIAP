"""build.py <rows.jsonl> <out-dir> <date> <commit>  -> xlsx + csv + sha256"""
import json, sys, csv, hashlib, os
from collections import Counter, defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
rows_f, outdir, DATE, COMMIT = sys.argv[1:5]
rows = [json.loads(l) for l in open(rows_f)]
TIERS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(rows_f)), 'tiers.json')))
AG = ['fundamental', 'risk', 'forecast', 'comparison', 'quality', 'liquidity']
H = ['Market', 'Country', 'Exchange', 'Ticker', 'Name', 'ISIN', 'Sector', 'Currency', 'Price', 'Price date (scan)', 'Statement period end',
     'Investment tier', 'Freshness tier', 'Official score', 'Official confidence', 'Scan time (UTC)', 'Official call', 'Evidence status'] + \
    [f'{a} vote' if i == 0 else f'{a} vote' for i, a in enumerate(AG) for _ in [0]] 
H = H[:18]
for a in AG: H += [f'{a.capitalize()} vote', f'{a.capitalize()} confidence']
H += ['Agent 9 status', "Altman Z''", 'Zmijewski P(distress)', 'Risk level', 'Risk status', 'Risk calibration', 'Risk price date', 'Risk reasons',
      'Performance absolute', 'Performance vs sector', 'Performance percentile', 'Performance peers', 'Performance reasons', 'Data note']
def mk(r):
    res = r['res'] or {}; led = r['ledger'] or {}; co = res.get('company') or {}; fe = res.get('fundamentalEvidence') or {}
    dis = res.get('distress') or {}; rk = r['risk']; pf = r['perf']; rel = pf.get('relative') or {}
    sg = {s.get('agent'): s for s in res.get('signals') or []}
    asof = rk.get('asOf') or {}; pasof = pf.get('asOf') or {}
    period = asof.get('filingPeriodEnd') or pasof.get('filingPeriodEnd') or fe.get('reportPeriod')
    fin = rk.get('status') == 'NOT_APPLICABLE' or bool(fe.get('financialSector'))
    rl = rk.get('level'); pa = pf.get('absoluteLevel')
    if fin: note = 'financial institution'
    elif not res and rl is None and pa is None: note = 'no data'
    elif rl is None or pa is None or rk.get('status') == 'PARTIAL': note = 'partial' if (rl is not None or pa is not None or res) else 'no data'
    else: note = ''
    if rl is None and pa is None and not fin and not res: note = 'no data'
    z = dis.get('altman_z_double_prime'); zm = dis.get('distress_probability')
    row = [f"{r['country']}:{r['exchange']}", r['country'], r['exchange'], r['ticker'], led.get('name') or res.get('name') or r['inst'].get('name'),
           res.get('isin') or r['inst'].get('isin'), co.get('sector') or r['inst'].get('sector'), res.get('currency') or r['inst'].get('currency'),
           co.get('price'), (co.get('price_observed_at') or '')[:10], period, TIERS.get(f"{r['country']}:{r['exchange']}", {}).get(r['ticker'], {}).get('tier'), fe.get('freshnessTier'), led.get('score'), led.get('confidence'),
           (led.get('analyzed_at') or '')[:19].replace('T', ' '), led.get('call'), led.get('evidence_status')]
    for a in AG:
        s = sg.get(a); row += [None if not s else round(s['vote'], 3), None if not s else round(s['confidence'], 3)]
    row += [dis.get('status'), None if z is None else round(z, 3), None if zm is None else round(zm, 4), rl,
            rk.get('status') if 'status' in rk else f"http {rk.get('http')}", rk.get('calibration'), (asof.get('priceObservedAt') or '')[:10],
            '; '.join(rk.get('reasons') or rk.get('hardReasons') or []), pa, rel.get('level'), rel.get('compositePercentile'),
            rel.get('peerCount'), '; '.join(pf.get('reasons') or []), note]
    return row
data = [mk(r) for r in rows]
ci = {h: i for i, h in enumerate(H)}
# unique issuers: one row per ISIN (XETRA kept over FRANKFURT); rows without ISIN stay as they are
seen = {}; UNIQUE = []
for r in sorted(data, key=lambda r: (r[0] != 'DE:XETRA', r[0])):
    isin = r[ci['ISIN']]
    if isin:
        if isin in seen: continue
        seen[isin] = 1
    UNIQUE.append(r)
wb = Workbook(); ws = wb.active; ws.title = 'All companies'
HF = PatternFill('solid', fgColor='1F3864')
def sheet(ws, rs):
    ws.append(H)
    for r in rs: ws.append(r)
    for c in ws[1]: c.font = Font(bold=True, color='FFFFFF'); c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical='center')
    ws.freeze_panes = 'E2'; ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(H): ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = 60 if 'reasons' in h else (34 if h == 'Name' else max(10, min(20, len(h) + 2)))
sheet(ws, data)
markets = []
for r in data:
    if r[0] not in markets: markets.append(r[0])
for m in markets:
    sheet(wb.create_sheet(m.replace(':', ' ')[:31]), [r for r in data if r[0] == m])
RL = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'none']; PL = ['STRONG', 'STABLE', 'WEAK', 'DETERIORATING', 'none']
def lv(v): return v if v else 'none'
TIERLIST = ['BUY', 'ACCUMULATE', 'HOLD', 'REDUCE', 'SELL', 'NO_RECOMMENDATION', 'none']; FRESH = sorted({lv(r[ci['Freshness tier']]) for r in data}); EV = sorted({lv(r[ci['Evidence status']]) for r in data})
S = wb.create_sheet('Summary'); S.append(['Counts and % of companies per market (percentages are of the market row count)']); S['A1'].font = Font(bold=True)
def block(title, col, cats):
    S.append([]); S.append([title]); S.cell(S.max_row, 1).font = Font(bold=True)
    S.append(['Market', 'Companies'] + [c for c in cats] + [f'{c} %' for c in cats])
    for c in S[S.max_row]: c.font = Font(bold=True)
    for m in markets + ['ALL', 'ALL (unique issuers)']:
        rs = [r for r in data if m == 'ALL' or r[0] == m] if m != 'ALL (unique issuers)' else UNIQUE; n = len(rs); cnt = Counter(lv(r[ci[col]]) for r in rs)
        S.append([m, n] + [cnt.get(c, 0) for c in cats] + [round(100 * cnt.get(c, 0) / n, 1) if n else None for c in cats])
block('Risk Agent level', 'Risk level', RL); block('Performance absolute level', 'Performance absolute', PL)
block('Performance vs sector level', 'Performance vs sector', PL); block('Investment tier', 'Investment tier', TIERLIST); block('Freshness tier (fundamental statements)', 'Freshness tier', FRESH); block('Evidence status', 'Evidence status', EV)
S.column_dimensions['A'].width = 30
def cross(name, rcol, ccol, rcats, ccats):
    X = wb.create_sheet(name); X.append([f'{rcol} (rows) x {ccol} (columns), all markets, company counts']); X['A1'].font = Font(bold=True)
    X.append([''] + ccats + ['Total']); cnt = Counter((lv(r[ci[rcol]]), lv(r[ci[ccol]])) for r in data)
    for a in rcats: X.append([a] + [cnt.get((a, b), 0) for b in ccats] + [sum(cnt.get((a, b), 0) for b in ccats)])
    X.append(['Total'] + [sum(cnt.get((a, b), 0) for a in rcats) for b in ccats] + [len(data)])
    for c in X[2]: c.font = Font(bold=True)
    X.column_dimensions['A'].width = 26
cross('Risk x Performance', 'Risk level', 'Performance absolute', RL, PL); cross('Tier x Risk', 'Investment tier', 'Risk level', TIERLIST, RL)
de = [r for r in data if r[1] == 'DE']
def why(r):
    if r[ci['Risk level']] is not None: return None
    reasons = r[ci['Risk reasons']] or ''
    if r[ci['Risk status']] == 'NOT_APPLICABLE': return 'financial institution (Risk models not applicable by design)'
    if 'data not yet available' in reasons.lower() or 'no stored' in reasons.lower(): return 'no stored statement values'
    if 'fewer than 2' in reasons: return 'fewer than 2 solvency models have their inputs (no retained earnings / current liabilities)'
    return 'statement values rejected as impossible'
cz = Counter((r[2], why(r)) for r in de if why(r))
pu = Counter((r[2], r[ci['Freshness tier']]) for r in de)
GERMANY_NOTES = ['GERMANY (XETRA and FRANKFURT): why many rows have no Risk level and an unknown statement period.',
  'Root cause of PERIOD_UNKNOWN: for 705 of the 895 German rows (about 79%) the only statement source is "official-boerse-frankfurt-historical-key-data" (Deutsche Boerse key data). It carries balance-sheet totals without a balance date, without retained earnings and without interest expense. Official ESEF/annual-report statements exist only for regulated-market issuers (e.g. 36 XETRA rows are LAST_ANNUAL_FILING); open-market issuers have no machine-readable official statements integrated.']
GERMANY_NOTES += [f'  Freshness tier {t} on {m}: {n} rows' for (m, t), n in sorted(pu.items(), key=lambda kv: -kv[1])]
GERMANY_NOTES += ['Causes of "no Risk level" in Germany (counts of rows):'] + [f'  {m}: {w}: {n}' for (m, w), n in sorted(cz.items(), key=lambda kv: -kv[1])]
GERMANY_NOTES += ['Nothing was filled in by guessing; the Risk Agent needs at least 2 of 3 solvency models (Altman needs retained earnings, Zmijewski needs current liabilities), which the key-data source does not provide.']
N = wb.create_sheet('Notes')
for l in [f'BIAP agents export, PILOT. Export date {DATE} (UTC). Server commit {COMMIT}.', f'Rows: {len(data)} companies in {len(markets)} market/exchange lists.', '',
          'Research tool, not investment advice. Advisory outputs of BIAP agents; no recommendation to buy or sell.', '',
          'Sources: stored scan ledger (official scan: tier, score, confidence, six agent votes, Agent 9 distress block, evidence status, scan price and date); '
          'cache-only POST /global/risk and /global/performance of the production server (stored statements and stored market snapshots only).',
          'Not used: live re-analysis, new downloads, any change to production. Read-only; no restart, no flag change.', '',
          'Limits:', '- The scan time differs per company; each row carries its own scan time and statement period end.',
          '- "Price date (scan)" is the price in the stored scan; "Risk price date" is the date of the market snapshot the Risk Agent used. They can differ.',
          '- Risk / Performance levels depend on stored annual statements; many companies have none (blank level).',
          '- Financial institutions (banks, insurers) get no Risk level by design (status NOT_APPLICABLE).',
          '- Performance peers are the sector peers in the stored peer reference; percentile is the composite percentile among peers.',
          '- Altman Z\'\' and Zmijewski come from the stored scan (Agent 9 block); the Risk Agent recomputes them from the stored statements, so values can differ slightly.',
          '- "Data note": financial institution = Risk not applicable; no data = no scan result and no level; partial = Risk or Performance level missing, or Risk status PARTIAL; empty = complete.',
          '- DE:FRANKFURT and DE:XETRA list many of the same issuers (two venues); they are separate rows in the market sheets; Summary has an ISIN-deduplicated row "ALL (unique issuers)" (XETRA kept).', '',
          *GERMANY_NOTES, '', 'Reproducibility: see the sha256 file next to this workbook.']:
    N.append([l])
N.column_dimensions['A'].width = 140
os.makedirs(outdir, exist_ok=True)
base = f'{outdir}/biap_agents_all_{DATE}_v2'
wb.save(base + '.xlsx')
with open(base + '.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f); w.writerow(H); w.writerows(data)
with open(base + '.sha256', 'w') as f:
    for ext in ('xlsx', 'csv'):
        f.write(hashlib.sha256(open(f'{base}.{ext}', 'rb').read()).hexdigest() + f'  biap_agents_all_{DATE}_v2.{ext}\n')
print(len(data), base)
