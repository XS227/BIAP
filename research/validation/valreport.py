"""valreport.py <verdicts-dir> <raw-dir> <out-dir> <date> <commit>: final workbook (one row per instrument), market sheets, Summary, Defects, Methodology, csv, sha256."""
import glob, gzip, json, os, re, sys, csv, hashlib
from collections import Counter, defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
vd, rd, out, DATE, COMMIT = sys.argv[1:6]
AG = [('fundamental', 'Fundamental agent'), ('risk', 'Risk agent (decision)'), ('forecast', 'Forecast agent'), ('comparison', 'Comparison agent'), ('quality', 'Quality agent'),
      ('liquidity', 'Liquidity agent'), ('agent9', 'Agent 9 (distress)'), ('altman', "Altman Z''"), ('zmijewski', 'Zmijewski'), ('risk_agent', 'Risk Agent (levels)'),
      ('perf_abs', 'Performance absolute'), ('perf_rel', 'Performance vs sector'), ('consistency', 'Final consistency')]
MARKETS = ['US:NASDAQ', 'US:NYSE', 'GB:LSE', 'IT:EURONEXT_MILAN', 'SE:NASDAQ_STOCKHOLM', 'NO:EURONEXT_OSLO', 'DE:XETRA', 'DE:FRANKFURT', 'FR:EURONEXT_PARIS', 'NL:EURONEXT_AMSTERDAM', 'FI:NASDAQ_HELSINKI', 'ES:BME_MADRID']
rows = []
for f in sorted(glob.glob(vd + '/*.jsonl')):
    for l in open(f): rows.append(json.loads(l))
# the one instrument that is in the production ledger but not in the stored list: not processed, shown, never fabricated
rows.append({'country': 'US', 'exchange': 'NYSE', 'ticker': 'AHT', 'verdicts': {k: ['FAIL', 'AGENT_FAILURE', 'not processed: ticker is in the production analysis ledger (in_universe=1) but absent from the stored universe list; production /global/performance answered HTTP 400'] for k, _ in AG},
             'checks': {k: 0 for k, _ in AG}, 'info': {'name': 'Ashford Hospitality Trust Inc Common Stock', 'notProcessed': True}})
def verification(k, r):
    v = r['verdicts'][k]; n = r['checks'].get(k, 0)
    if v[0] == 'PASS': return 'VERIFIED (independently recomputed)' if n else 'EXECUTED ONLY (range/consistency checks, nothing recomputed)'
    if v[0] == 'FAIL': return 'EXECUTION FAILURE' if v[1] == 'AGENT_FAILURE' else 'CHECK FAILED'
    if v[0] == 'NOT_APPLICABLE': return 'NOT APPLICABLE'
    return 'NO RESULT'
H = ['Market', 'Country', 'Exchange', 'Ticker', 'Name', 'ISIN', 'Sector', 'Price date (staging analysis)', 'Statement period end', 'Final call', 'Investment tier', 'Official scan time (UTC)', 'Official score', 'Official confidence', 'Live call (staging)']
for k, n in AG: H += [f'{n} verdict', f'{n} class', f'{n} verification', f'{n} reason']
def mk(r):
    i = r['info']; row = [f"{r['country']}:{r['exchange']}", r['country'], r['exchange'], r['ticker'], i.get('name'), i.get('isin'), i.get('sector'), i.get('priceDate'), i.get('periodEnd'),
                          i.get('call'), i.get('tier'), i.get('officialAt'), i.get('officialScore'), i.get('officialConf'), i.get('liveCall')]
    for k, _ in AG:
        v = r['verdicts'][k]; row += [v[0], v[1], verification(k, r), v[2]]
    return row
data = [mk(r) for r in rows]
wb = Workbook(); ws = wb.active; ws.title = 'All instruments'
HF = PatternFill('solid', fgColor='1F3864'); G = PatternFill('solid', fgColor='C6EFCE'); R_ = PatternFill('solid', fgColor='FFC7CE'); Y = PatternFill('solid', fgColor='FFEB9C'); N = PatternFill('solid', fgColor='D9D9D9')
FILL = {'PASS': G, 'FAIL': R_, 'INSUFFICIENT_DATA': Y, 'NOT_APPLICABLE': N}
def sheet(ws, rs):
    ws.append(H)
    for r in rs: ws.append(r)
    for c in ws[1]: c.font = Font(bold=True, color='FFFFFF'); c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical='center')
    vcols = [i for i, h in enumerate(H) if h.endswith(' verdict')]
    for row in ws.iter_rows(min_row=2):
        for i in vcols:
            f = FILL.get(row[i].value)
            if f: row[i].fill = f
    ws.freeze_panes = 'F2'; ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(H): ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = 60 if h.endswith(' reason') else 34 if h == 'Name' else 22 if h.endswith('verification') else 14
sheet(ws, data)
for m in MARKETS: sheet(wb.create_sheet(m.replace(':', ' ')[:31]), [d for d in data if d[0] == m])
VC = ['PASS', 'FAIL', 'NOT_APPLICABLE', 'INSUFFICIENT_DATA']
# ---- Summary
S = wb.create_sheet('Summary')
S.append(['A. Verdict counts per agent, all markets (PASS / FAIL / NOT_APPLICABLE / INSUFFICIENT_DATA)']); S['A1'].font = Font(bold=True)
S.append(['Agent'] + VC + [f'{c} %' for c in VC] + ['Total']); [setattr(c, 'font', Font(bold=True)) for c in S[2]]
cnt = {k: Counter(r['verdicts'][k][0] for r in rows) for k, _ in AG}
for k, n in AG:
    t = len(rows); S.append([n] + [cnt[k][c] for c in VC] + [round(100 * cnt[k][c] / t, 1) for c in VC] + [t])
S.append([]); S.append(['B. Coverage, correctness and execution errors, separately per agent (all markets)']); S.cell(S.max_row, 1).font = Font(bold=True)
S.append(['Agent', 'Applicable (not N/A)', 'Result produced (PASS+FAIL, excl. execution failure)', 'Coverage % (result / applicable)', 'Independently VERIFIED correct',
          'Executed only (not recomputed)', 'Calculation / consistency defects (CHECK FAILED)', 'Execution failures (HTTP 400, absent)', 'Verified-correct % of results', 'Missing data (INSUFFICIENT_DATA)'])
[setattr(c, 'font', Font(bold=True)) for c in S[S.max_row]]
for k, n in AG:
    app = len(rows) - cnt[k]['NOT_APPLICABLE']
    ex = sum(1 for r in rows if r['verdicts'][k][1] == 'AGENT_FAILURE'); chk = sum(1 for r in rows if r['verdicts'][k][0] == 'FAIL' and r['verdicts'][k][1] != 'AGENT_FAILURE')
    ver = sum(1 for r in rows if r['verdicts'][k][0] == 'PASS' and r['checks'].get(k, 0)); exo = sum(1 for r in rows if r['verdicts'][k][0] == 'PASS' and not r['checks'].get(k, 0))
    res = cnt[k]['PASS'] + chk
    S.append([n, app, res, round(100 * res / app, 1) if app else None, ver, exo, chk, ex, round(100 * ver / res, 1) if res else None, cnt[k]['INSUFFICIENT_DATA']])
def mtable(title, k):
    S.append([]); S.append([title]); S.cell(S.max_row, 1).font = Font(bold=True)
    S.append(['Market', 'Instruments'] + VC + ['Execution failures', 'Verified correct']); [setattr(c, 'font', Font(bold=True)) for c in S[S.max_row]]
    for m in MARKETS + ['ALL']:
        rs = [r for r in rows if m == 'ALL' or f"{r['country']}:{r['exchange']}" == m]; c = Counter(r['verdicts'][k][0] for r in rs)
        S.append([m, len(rs)] + [c[x] for x in VC] + [sum(1 for r in rs if r['verdicts'][k][1] == 'AGENT_FAILURE'), sum(1 for r in rs if r['verdicts'][k][0] == 'PASS' and r['checks'].get(k, 0))])
for k, n in AG: mtable(f'C. {n}: per market', k)
S.append([]); S.append(['Row counts']); S.cell(S.max_row, 1).font = Font(bold=True)
S.append([f'{len(rows)} instrument rows = {len(rows)-1} processed in the staging run + 1 (AHT) listed but not processed.'])
S.column_dimensions['A'].width = 34
for c in 'BCDEFGHIJK': S.column_dimensions[c].width = 22
# ---- Missing-data causes
M = wb.create_sheet('Missing-data causes')
def cause(v):
    d = v[2].lower()
    m = re.search(r'missing ([a-z_,]+)', d)
    if m: return 'missing: ' + m.group(1)
    if 'data not yet available' in d or 'no stored' in d: return 'no stored statement values'
    if 'fewer than 2' in d: return 'fewer than 2 solvency models'
    if 'abstains' in d: return 'abstains (confidence 0)'
    return d[:60]
M.append(['Missing-data cause (INSUFFICIENT_DATA verdicts) by agent and market. Germany rows are DE:XETRA and DE:FRANKFURT.']); M['A1'].font = Font(bold=True)
M.append(['Agent', 'Market', 'Cause', 'Instruments']); [setattr(c, 'font', Font(bold=True)) for c in M[2]]
causes = defaultdict(Counter)
for r in rows:
    for k, _ in AG:
        v = r['verdicts'][k]
        if v[0] == 'INSUFFICIENT_DATA' and k in ('risk_agent', 'agent9', 'altman', 'zmijewski', 'perf_abs', 'perf_rel'): causes[(k, f"{r['country']}:{r['exchange']}")][cause(v)] += 1
for (k, m), c in sorted(causes.items()):
    for cs, n in c.most_common(4): M.append([dict(AG)[k], m, cs, n])
M.column_dimensions['A'].width = 26; M.column_dimensions['B'].width = 24; M.column_dimensions['C'].width = 70
# ---- Defects
D = wb.create_sheet('Defects')
D.append(['ID', 'Severity', 'Agent / area', 'Scope', 'Instruments', 'Class', 'Finding', 'Examples', 'Status']); [setattr(c, 'font', Font(bold=True)) for c in D[1]]
fail400 = [f"{r['country']}:{r['exchange']}:{r['ticker']}" for r in rows if r['verdicts']['fundamental'][1] == 'AGENT_FAILURE' and not r['info'].get('notProcessed')]
r22 = [f"{r['country']}:{r['exchange']}:{r['ticker']}" for r in rows if r['verdicts']['risk_agent'][0] == 'FAIL' and r['verdicts']['risk_agent'][1] == 'INCONSISTENT']
zc = [r for r in rows if r['info'].get('compZeroConfVote')]
sp = [float(m.group(1)) for r in rows for m in [re.search(r'spread A-B ([+-]\d+\.\d+)', r['verdicts']['zmijewski'][2])] if m]
live_block = [r for r in rows if r['info'].get('officialEvidence') == 'PASS' and r['info'].get('liveEvidence') == 'BLOCK']
def add(*a): D.append(list(a))
add('D1', 'medium', 'Universe / API', 'US NYSE 11, US NASDAQ 7, SE 1', len(fail400), 'AGENT_FAILURE',
    'The stored universe list contains these tickers but the provider lookup used by /global/analyze and /global/performance rejects them (HTTP 400 "not listed in the official universe"). 18 are bonds, floating-rate funds or SPAC shells carried as "Common Stock"; NOTE (SE, an ordinary share) is also rejected. Cause of the rejection not located in the code.', ', '.join(fail400[:20]), 'open (not fixed)')
add('D2', 'low', 'Universe / ledger', 'US NYSE', 1, 'AGENT_FAILURE', 'AHT is in the production analysis ledger (in_universe=1, scored 2026-12-04) but absent from the stored NYSE list, so it was not part of the staging run; production /global/performance answers HTTP 400 for it.', 'US:NYSE:AHT', 'open')
add('D3', 'medium', 'Risk Agent', 'all', len(r22), 'INCONSISTENT', 'A level is given on fewer than 2 solvency models with status OK; the owner-approved D2 spec says such a level must carry status PARTIAL.', ', '.join(r22[:10]), 'open')
add('D4', 'low', 'Comparison agent', 'all', len(zc), 'presentation', 'The agent shows a non-zero vote while its confidence is 0 (benchmark not trusted). The weighting ignores it; the displayed vote can mislead.', ', '.join(f"{r['country']}:{r['ticker']}" for r in zc[:8]), 'open')
add('D5', 'info', 'Agent 9 / Risk', 'all', len(sp), 'documented variant', f"Zmijewski is computed with the rounded textbook coefficients (-4.3, -4.5, 5.7, -0.004). The Table-3 estimates (-4.336, -4.513, 5.679, +0.004) give an index that differs by {min(sp):+.3f} to {max(sp):+.3f}. Both are published forms; the agent matches one exactly.", 'all Zmijewski rows', 'observation')
old_price = [x for x in rows if (x['info'].get('priceDate') or '9') < '2026-11-01']
add('D6', 'high', 'Market data (staging copy)', 'all', len(old_price), 'stale input', 'The market snapshot stored on disk gives a price dated before 2026-11-01 (mostly 2026-10-14) for these instruments, although the official scan of 2026-12-04 used newer prices. In offline staging the live analysis, the Risk Agent and the Performance Agent therefore read the old price (evidence BLOCK: fresh_price missing). Production refreshes prices online only for instruments that are analysed (PR E writes the snapshot on analysis).', ', '.join(f"{x['country']}:{x['ticker']}" for x in old_price[:8]), 'open; price refresh coverage to be decided')
add('D7', 'info', 'Decision', 'all', len(live_block), 'staging artefact', 'In the offline staging run the live evidence status is BLOCK (price too old, no download possible) where the stored official scan has PASS. The headline call stays the stored official value and the investment overlay caps a BUY to HOLD, so no contradiction was counted; the live score differs from the official score for these instruments.', ', '.join(f"{r['country']}:{r['ticker']}" for r in live_block[:8]), 'observation')
D.column_dimensions['G'].width = 90; D.column_dimensions['H'].width = 60
for row in D.iter_rows(min_row=2):
    for c in row: c.alignment = Alignment(wrap_text=True, vertical='top')
# ---- Methodology
T = wb.create_sheet('Methodology')
for l in [f'BIAP full agent validation, PILOT, report date {DATE}. Code commit under test: {COMMIT} (staging re-analysis). Research tool, not investment advice.', '',
 'WHAT WAS RUN (execution): every listed instrument of the 12 covered market lists was re-analysed on an offline staging server (outbound network blocked) over a copy of the production data: /global/analyze, /global/risk and /global/performance. Production was not touched; no flag or official snapshot was changed.',
 'Instruments: 7,603 rows = 7,602 processed + 1 (AHT) not processed. Execution failures are shown as AGENT_FAILURE, never replaced by a value.', '',
 'WHAT WAS INDEPENDENTLY VERIFIED (correctness): column "verification" says how each result was checked.',
 '  VERIFIED = at least one figure was recomputed independently from the company statement fields and matched (tolerance = last displayed digit).',
 '  EXECUTED ONLY = the agent produced a result inside its allowed ranges, but no figure could be recomputed (e.g. no number in the reasoning).',
 '  CHECK FAILED = a recomputed figure or rule disagrees with the agent. EXECUTION FAILURE = HTTP error or absent output. NO RESULT = insufficient data. NOT APPLICABLE = model not applicable (financial institutions).', '',
 'Reference formulas (written from the literature and owner-approved specs, not from the agent code):',
 "  Altman Z'' (1995) = 6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 BVE/TL; zones SAFE > 2.6, GREY 1.1-2.6, DISTRESS < 1.1.",
 '  Zmijewski (1984) probit; two published parameterisations accepted (see Defects D5). P = Phi(index).',
 '  Risk level: severe signs (Altman distress, Ohlson >= 0.5, Zmijewski >= 0.5, interest coverage < 1) and elevated signs (grey zone, Ohlson >= 0.038, Zmijewski >= 0.35, coverage < 1.5, volatility or drawdown >= 50%, negative equity); CRITICAL = going concern or all four severe + negative equity; HIGH >= 3 severe; MEDIUM >= 1 severe or >= 2 elevated; else LOW. Calibration: preliminary for US, not_calibrated elsewhere.',
 '  Performance: composite = mean of metric scores; percentile = mid-rank among the stored peer values of the stated scope (sector+market, sector or market); level vs sector from the quartile cut-offs.',
 '  Decision agents: figures shown in each reasoning (revenue growth, margin change, drawdown, volatility, liabilities/|equity|, debt/|operating cash flow|, current ratio, returns, volume ratio, 52-week position, P/E when currencies match, net margin, cash conversion, ROA) are recomputed from the company fields.', '',
 'LIMITS (not done in this workbook): (1) statement values were not compared with the original filings and market prices of an external source; that needs the documented reference cases and is a separate step. (2) The six decision agents are verified on the numbers they display, not on every internal rule/weight. (3) P/E with a different reporting currency is not recomputed (needs an FX reference). (4) The staging analysis is offline: live evidence, live scores, Risk and Performance use the stored market snapshot, which is dated 2026-10-14 for most instruments (Defects D6). Arithmetic is checked against those same inputs; the official scan columns are the stored production ledger values of 2026-12-04.', '',
 'Sanitised research data only: tickers, names, ISINs, sectors and agent outputs. No credentials and no raw private records.']:
    T.append([l])
T.column_dimensions['A'].width = 160
os.makedirs(out, exist_ok=True); base = f'{out}/biap_agent_validation_{DATE}'
wb.save(base + '.xlsx')
with open(base + '.csv', 'w', newline='', encoding='utf-8') as f: w = csv.writer(f); w.writerow(H); w.writerows(data)
with open(base + '.sha256', 'w') as f:
    for e in ('xlsx', 'csv'): f.write(hashlib.sha256(open(f'{base}.{e}', 'rb').read()).hexdigest() + f'  biap_agent_validation_{DATE}.{e}\n')
print(len(data), base)
