"""valreport2.py <before-verdicts> <after-verdicts> <after-raw-dir> <recovery_us.json> <indep.json> <reread-backup-dir> <out-dir> <date> <commit>
Final before/after workbook: per-instrument verdicts (after, with the before verdict), market sheets, Before-vs-after coverage per agent and market,
verified-calculation counts, recovered data with official sources, remaining missing data with reasons, independent source validation, defects."""
import csv, glob, gzip, hashlib, json, os, re, sys
from collections import Counter, defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
bv, av, raw_dir, rec_f, iv_f, reread_dir, out, DATE, COMMIT = sys.argv[1:10]
AG = [('fundamental', 'Fundamental agent'), ('risk', 'Risk agent (decision)'), ('forecast', 'Forecast agent'), ('comparison', 'Comparison agent'), ('quality', 'Quality agent'),
      ('liquidity', 'Liquidity agent'), ('agent9', 'Agent 9 (distress)'), ('altman', "Altman Z''"), ('zmijewski', 'Zmijewski'), ('risk_agent', 'Risk Agent (levels)'),
      ('perf_abs', 'Performance absolute'), ('perf_rel', 'Performance vs sector'), ('consistency', 'Final consistency')]
MARKETS = ['US:NASDAQ', 'US:NYSE', 'GB:LSE', 'IT:EURONEXT_MILAN', 'SE:NASDAQ_STOCKHOLM', 'NO:EURONEXT_OSLO', 'DE:XETRA', 'DE:FRANKFURT', 'FR:EURONEXT_PARIS', 'NL:EURONEXT_AMSTERDAM', 'FI:NASDAQ_HELSINKI', 'ES:BME_MADRID']
VC = ['PASS', 'FAIL', 'NOT_APPLICABLE', 'INSUFFICIENT_DATA']
def load(d):
    rows = {}
    for f in sorted(glob.glob(d + '/*.jsonl')):
        for l in open(f):
            r = json.loads(l); rows[(r['country'], r['exchange'], r['ticker'])] = r
    return rows
B, A = load(bv), load(av)
keys = sorted(set(A) | set(B), key=lambda k: (MARKETS.index(f'{k[0]}:{k[1]}'), k[2]))
added = [k for k in keys if k in A and k not in B]; removed = [k for k in keys if k in B and k not in A]
def verification(k, r):
    v = r['verdicts'][k]; n = r['checks'].get(k, 0)
    if v[0] == 'PASS': return 'VERIFIED' if n else 'EXECUTED ONLY'
    if v[0] == 'FAIL': return 'EXECUTION FAILURE' if v[1] == 'AGENT_FAILURE' else 'CHECK FAILED'
    return 'NOT APPLICABLE' if v[0] == 'NOT_APPLICABLE' else 'NO RESULT'
H = ['Market', 'Country', 'Exchange', 'Ticker', 'Name', 'ISIN', 'Sector', 'Price date (staging)', 'Statement period end', 'Final call', 'Universe status']
for k, n in AG: H += [f'{n} verdict', f'{n} before', f'{n} class', f'{n} verification', f'{n} reason']
def mk(k):
    r = A.get(k) or B.get(k); i = r['info']; row = [f'{k[0]}:{k[1]}', k[0], k[1], k[2], i.get('name'), i.get('isin'), i.get('sector'), i.get('priceDate'), i.get('periodEnd'), i.get('call'),
                                                   'added since before-run' if k in added else 'not in after-run (removed)' if k in removed else 'unchanged']
    for a, _ in AG:
        v = A[k]['verdicts'][a] if k in A else ('NOT_RUN', '', 'instrument not in the after-run universe')
        bvv = B[k]['verdicts'][a][0] if k in B else 'NEW'
        row += [v[0], bvv, v[1], verification(a, A[k]) if k in A else '', v[2]]
    return row
data = [mk(k) for k in keys]
wb = Workbook(); ws = wb.active; ws.title = 'All instruments'
HF = PatternFill('solid', fgColor='1F3864'); FILL = {'PASS': PatternFill('solid', fgColor='C6EFCE'), 'FAIL': PatternFill('solid', fgColor='FFC7CE'), 'INSUFFICIENT_DATA': PatternFill('solid', fgColor='FFEB9C'), 'NOT_APPLICABLE': PatternFill('solid', fgColor='D9D9D9')}
def sheet(ws, rs):
    ws.append(H)
    for r in rs: ws.append(r)
    for c in ws[1]: c.font = Font(bold=True, color='FFFFFF'); c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical='center')
    vc = [i for i, h in enumerate(H) if h.endswith(' verdict')]
    for row in ws.iter_rows(min_row=2):
        for i in vc:
            f = FILL.get(row[i].value)
            if f: row[i].fill = f
    ws.freeze_panes = 'F2'; ws.auto_filter.ref = ws.dimensions
    for i, h in enumerate(H): ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = 60 if h.endswith(' reason') else 34 if h == 'Name' else 14
sheet(ws, data)
for m in MARKETS: sheet(wb.create_sheet(m.replace(':', ' ')[:31]), [d for d in data if d[0] == m])
def hdr(S, cells):
    S.append(cells); [setattr(c, 'font', Font(bold=True)) for c in S[S.max_row]]
# ---- Before vs after coverage
S = wb.create_sheet('Before vs after')
S.append(['Coverage before vs after, per agent and market. Coverage % = (PASS + FAIL excluding execution failures) / (instruments - NOT_APPLICABLE).']); S['A1'].font = Font(bold=True)
hdr(S, ['Agent', 'Market', 'Instr. before', 'Instr. after'] + [f'{c} before' for c in VC] + [f'{c} after' for c in VC] + ['Coverage % before', 'Coverage % after', 'Delta (pp)', 'Verified calcs before', 'Verified calcs after'])
def stats(D, a, m):
    rs = [r for k, r in D.items() if m == 'ALL' or f'{k[0]}:{k[1]}' == m]; c = Counter(r['verdicts'][a][0] for r in rs)
    app = len(rs) - c['NOT_APPLICABLE']; res = c['PASS'] + sum(1 for r in rs if r['verdicts'][a][0] == 'FAIL' and r['verdicts'][a][1] != 'AGENT_FAILURE')
    ver = sum(1 for r in rs if r['verdicts'][a][0] == 'PASS' and r['checks'].get(a, 0))
    return len(rs), c, (round(100 * res / app, 1) if app else None), ver
for a, n in AG:
    for m in MARKETS + ['ALL']:
        nb, cb, covb, vb = stats(B, a, m); na, ca, cova, va = stats(A, a, m)
        S.append([n, m, nb, na] + [cb[c] for c in VC] + [ca[c] for c in VC] + [covb, cova, None if covb is None or cova is None else round(cova - covb, 1), vb, va])
S.column_dimensions['A'].width = 26; S.column_dimensions['B'].width = 24
# ---- universe changes
U = wb.create_sheet('Universe changes')
U.append([f'Before-run instruments {len(B)}; after-run instruments {len(A)}; added {len(added)}; removed {len(removed)} (the stored universe lists are refreshed daily at 05:00 UTC).']); U['A1'].font = Font(bold=True)
hdr(U, ['Change', 'Market', 'Ticker', 'Name'])
for k in added: U.append(['added', f'{k[0]}:{k[1]}', k[2], A[k]['info'].get('name')])
for k in removed: U.append(['removed', f'{k[0]}:{k[1]}', k[2], B[k]['info'].get('name')])
# ---- Recovered data
R = wb.create_sheet('Recovered data')
rec = json.load(open(rec_f)); ok = [x for x in rec if x.get('ok')]
R.append([f'A. US instruments that had NO stored statements: {len(rec)} tried against SEC XBRL (staging copy only); {len(ok)} now have statements.']); R['A1'].font = Font(bold=True)
hdr(R, ['Ticker', 'Exchange', 'Name', 'Period end', 'Official source', 'Source URL', 'Fields recovered', 'Derived (marked)'])
for x in ok: R.append([x['ticker'], x['exchange'], x['name'], x.get('period_end'), x.get('provider'), x.get('url'), ', '.join(x.get('fields', {})), ', '.join(x.get('derived', []))])
R.append([]); R.append(['B. Retained earnings recovered from stored ORIGINAL ESEF filings by the ESEF re-read (staging copy), listed by comparing the backup with the current snapshots']); R.cell(R.max_row, 1).font = Font(bold=True)
hdr(R, ['Country', 'Exchange', 'Snapshot', 'Retained earnings (new)', 'Method'])
fund = '/home/ubuntu/staging-validation-20261206/data/fundamentals'
n_re = 0
for bk in [p for d in reread_dir.split(',') for p in glob.glob(d + '/fundamentals/*/*/*/latest.json')]:
    cur = '/home/ubuntu/staging-validation-20261206/data/fundamentals/' + bk.split('/fundamentals/')[1]
    try: d0, d1 = json.load(open(bk)), json.load(open(cur))
    except Exception: continue
    f0, f1 = d0.get('fundamentals') or {}, d1.get('fundamentals') or {}
    if f0.get('retained_earnings') is None and f1.get('retained_earnings') is not None:
        parts = bk.split('/'); R.append([parts[-4], parts[-3], parts[-2], f1['retained_earnings'], ((d1.get('raw_provider_fields') or {}).get('esef_reread') or {}).get('method') or 'esef_reread']); n_re += 1
R.append([]); R.append([f'C. Derived values (marked in raw_provider_fields, never overwrite a reported value)']); R.cell(R.max_row, 1).font = Font(bold=True)
dc = Counter(); 
for f in glob.glob(raw_dir + '/*.jsonl.gz'):
    for l in gzip.open(f, 'rt'):
        x = json.loads(l)
        if x['analyze']['http'] != 200: continue
        rp = (x['analyze']['body'].get('company') or {}).get('raw_provider_fields') or {}
        for key in ('eps_derived', 'operating_income_derived'):
            if key in rp: dc[(key, f"{x['country']}:{x['exchange']}")] += 1
        meta = rp.get('oam_credit_extraction') or {}
        if meta.get('operating_income_method') and meta['operating_income_method'] != 'tagged': dc[('esef_operating_income:' + meta['operating_income_method'], f"{x['country']}:{x['exchange']}")] += 1
        if meta.get('retained_earnings_method') and 'split' in str(meta['retained_earnings_method']): dc[('esef_retained_earnings:' + meta['retained_earnings_method'], f"{x['country']}:{x['exchange']}")] += 1
hdr(R, ['Derived field / method', 'Market', 'Instruments'])
for (k, m), n in sorted(dc.items()): R.append([k, m, n])
for c, w in zip('ABCDEFGH', (30, 22, 40, 14, 40, 70, 40, 24)): R.column_dimensions[c].width = w
# ---- Remaining missing
M = wb.create_sheet('Remaining missing data')
def cause(v):
    d = v[2].lower(); m = re.search(r'missing ([a-z_,]+)', d)
    if m: return 'missing inputs: ' + m.group(1)
    if 'data not yet available' in d or 'no stored' in d: return 'no stored statement values'
    if 'fewer than 2' in d: return 'fewer than 2 solvency models have inputs'
    if 'impossible' in d: return 'statement values rejected by the data-quality guard (implausible)'
    if 'no peer scope' in d: return 'no peer group large enough (sector+market >= 20, sector >= 30, market >= 20)'
    if 'abstains' in d: return 'abstains: ' + re.sub(r'^abstains \(confidence 0\)[;: ]*', '', d)[:80]
    return d[:80]
M.append(['Remaining INSUFFICIENT_DATA after the fixes: reason by agent and market (counts of instruments).']); M['A1'].font = Font(bold=True)
hdr(M, ['Agent', 'Market', 'Reason', 'Instruments'])
cc = defaultdict(Counter)
for k, r in A.items():
    for a, _ in AG:
        v = r['verdicts'][a]
        if v[0] == 'INSUFFICIENT_DATA': cc[(a, f'{k[0]}:{k[1]}')][cause(v)] += 1
for (a, m), c in sorted(cc.items()):
    for cs, n in c.most_common(5): M.append([dict(AG)[a], m, cs, n])
M.append([]); M.append(['US instruments still without statements after the SEC recovery run (staging): reason']); M.cell(M.max_row, 1).font = Font(bold=True)
def rc(e):
    e = e.lower()
    if 'no annual 10-k/20-f period' in e: return 'SEC has no annual filing yet (new registrant / interim only)'
    if 'http' in e and 'sec request failed' in e: return 'SEC publishes no XBRL company facts (HTTP 404; e.g. Canadian MJDS 40-F filers)'
    if 'stale' in e: return 'latest SEC annual filing is stale (older than the freshness limit)'
    if 'identity does not match' in e: return 'SEC entity name does not match the listed issuer (identity guard)'
    if 'no standard ifrs' in e or 'no standard us-gaap' in e: return 'no standard XBRL statements for this issuer'
    return e[:80]
rcc = Counter(rc(x['error']) for x in rec if not x.get('ok'))
hdr(M, ['Reason', 'Instruments'])
for k, n in rcc.most_common(): M.append([k, n])
for c, w in zip('ABCD', (26, 24, 80, 12)): M.column_dimensions[c].width = w
# ---- Independent validation
iv = json.load(open(iv_f)); I = wb.create_sheet('Independent validation')
cnt = Counter((c['check'], c['result']) for x in iv for c in x['checks']); byc = defaultdict(Counter)
for x in iv:
    for c in x['checks']: byc[x['market']][c['result']] += 1
I.append([f'Independent source validation: {len(iv)} sampled instruments across the 12 markets (PASS, INSUFFICIENT_DATA, FAIL and NOT_APPLICABLE results). Originals: SEC XBRL (US), stored original ESEF filing facts (EU), Yahoo daily close (price, FX).']); I['A1'].font = Font(bold=True)
hdr(I, ['Check', 'MATCH', 'MISMATCH', 'NO_ORIGINAL_SOURCE'])
for chk in sorted({k[0] for k in cnt}): I.append([chk, cnt[(chk, 'MATCH')], cnt[(chk, 'MISMATCH')], cnt[(chk, 'NO_ORIGINAL_SOURCE')]])
I.append([]); hdr(I, ['Market', 'MATCH', 'MISMATCH', 'NO_ORIGINAL_SOURCE'])
for m in MARKETS: I.append([m, byc[m]['MATCH'], byc[m]['MISMATCH'], byc[m]['NO_ORIGINAL_SOURCE']])
I.append([]); hdr(I, ['Market', 'Ticker', 'Sample class', 'Check', 'BIAP value', 'Original value', 'Diff %', 'Result', 'Original source / detail'])
for x in iv:
    if not x['checks']: I.append([x['market'], x['ticker'], x['class'], '-', None, None, None, 'NO_BIAP_INPUTS', x.get('note')])
    for c in x['checks']: I.append([x['market'], x['ticker'], x['class'], c['check'], c.get('biap'), c.get('source'), c.get('diff_pct'), c['result'], c.get('detail')])
I.column_dimensions['I'].width = 90
# ---- Germany
G = wb.create_sheet('Germany')
G.append(['Germany (XETRA and FRANKFURT): why Altman Z\'\' / Risk / Performance are missing, by source quality of the stored statements (after-run).']); G['A1'].font = Font(bold=True)
hdr(G, ['Market', 'Evidence tier', 'Statement source', 'Altman verdict', 'Instruments'])
gc = Counter(); rawde = {}
for f in glob.glob(raw_dir + '/DE__*.jsonl.gz'):
    for l in gzip.open(f, 'rt'):
        x = json.loads(l)
        if x['analyze']['http'] != 200: continue
        co = x['analyze']['body']['company']; srcs = sorted({s['provider'].split('+')[0].replace('cached:', '')[:34] for s in co['sources'] if s.get('period_end')})
        k = (x['exchange'], (x['analyze']['body'].get('fundamentalEvidence') or {}).get('freshnessTier'), ' / '.join(srcs[:2]) or 'none with a period', A[(x['country'], x['exchange'], x['ticker'])]['verdicts']['altman'][0])
        gc[k] += 1
for k, n in sorted(gc.items(), key=lambda kv: -kv[1])[:40]: G.append(list(k) + [n])
G.append([]); G.append(['Reading: PERIOD_UNKNOWN / "none with a period" rows rely on non-official company master data (no balance date, no retained earnings). Their official annual reports are not machine-readable (Bundesanzeiger / Unternehmensregister) or not in ESEF scope (open-market issuers); no value was invented.'])
G.column_dimensions['C'].width = 60
# ---- Defects
D = wb.create_sheet('Defects')
hdr(D, ['ID', 'Severity', 'Area', 'Finding', 'Instruments', 'Status', 'Resolution / PR', 'Evidence'])
def dd(*a): D.append(list(a))
dd('D1', 'medium', 'Universe filter', '19 listed instruments rejected with HTTP 400. 18 are correct exclusions (5 bond lines, 1 structured product, 3 closed-end funds, 8 SPAC shells, BDC PFLT) and are NOT_APPLICABLE; NOTE (NOTE AB, Stockholm) was a false positive of the " NOTE " debt-note name token.', 19, 'FIXED (merged)', 'PR O #161 (NOTE), PR U #167 (precise message)', 'tests/test_global_ordinary_equity_note_name.py, tests/test_global_route_membership.py')
dd('D2', 'low', 'Ledger', 'AHT: ledger row kept until the next scan sync demotes tickers missing from the reader list (it left the NYSE list on 2026-12-06 05:00).', 1, 'SELF-HEALS at the next scan sync', 'no code change', 'analysis_ledger.sync_universe demote_missing')
dd('D3', 'low', 'Risk Agent', 'Level on fewer than 2 solvency models with status OK for 22 financial issuers; owner decision: PARTIAL for them too.', 22, 'FIXED (merged)', 'PR T #166', 'tests/test_risk_agent.py (3)')
dd('D4', 'low', 'Comparison agent', 'Non-zero P/B vote with confidence 0 looked like a result; labelled information only, zero weight.', 205, 'FIXED (merged)', 'PR P #162', 'tests/test_global_financial_interim_reasons.py')
dd('D5', 'info', 'Agent 9 / Risk', 'Zmijewski specification: rounded published probit form (-4.3, -4.5, 5.7, -0.004, Phi link); a four-decimal variant assumed earlier could not be confirmed and is dropped.', 'all', 'RESOLVED (merged)', 'PR R #164', 'docs/agents/zmijewski_spec_20261206.md + regression test')
dd('D6', 'high', 'Market data', 'Stored market snapshots dated 2026-10-14 read by Risk/Performance for instruments not analysed recently. PR E (released 2026-12-05) writes the snapshot on every analysis incl. scans; no scan has run since. Expected to heal at the next scheduled refresh (EU Mon 17:00, US Mon 21:15 UTC); to be verified then.', 7457, 'PENDING VERIFICATION', 'no code change if the refresh heals it', 'cannot be proven in offline staging')
dd('D7', 'info', 'Decision', 'Staging artefact: live evidence BLOCK because staging is offline and reads the old stored price; stored official scan values unchanged.', 6801, 'NOT A DEFECT', '-', 'investment overlay caps BUY to HOLD')
dd('D8', 'high', 'SEC reader', 'Annual 40-F facts (US-GAAP) ignored; listing descriptors ("Ordinary Share", "Subordinate Voting Shares", ADS) not stripped from the issuer name: foreign filers without statements (CIGI, DSGX, EPRX, FSV, ASND, DOO ...).', '64 US recovered', 'FIXED in PR, awaiting owner review of staging counts', 'PR N #160', 'tests/test_global_sec_40f_us_gaap.py, tests/test_global_sec_identity.py')
dd('D9', 'medium', 'SEC reader', 'No current EPS fact (Airbnb, ADT ...): P/E unavailable although profitable; stale EPS of an older year could be carried.', '33 derived of 188 refreshed', 'FIXED in PR, awaiting owner review of staging counts', 'PR Q #163', 'tests/test_global_sec_derived_eps.py')
dd('D10', 'medium', 'Retained earnings', 'ESEF split equity columns (ASML, ENI), BMW and LVMH lines (earlier PRs), combined retained-earnings/reserves columns (approximate, labelled) and 104+103 stored snapshots recoverable from stored original filings.', '152 Altman gained (all markets)', 'FIXED (merged); re-read applied on staging only', 'PR H/I/J/L, PR S #165; production re-read needs owner approval', 'tests/test_global_esef_credit_fields.py')
dd('D11', 'medium', 'Germany', 'About 79% of German rows rely on Deutsche Boerse key data (no balance date, no retained earnings); no machine-readable official source integrated for them; ESEF gains for Germany are about 4 rows.', '705 rows', 'OPEN (genuinely unavailable in the integrated sources)', '-', 'sheet Germany')
dd('D12', 'low', 'Data-quality guard', 'Statements with net income > 5x total assets are rejected (43 instruments, tiny shells and GB lines); some genuine, some unit errors (EPH).', 43, 'OPEN (kept conservative)', '-', 'sheet Remaining missing data')
dd('D13', 'high', 'ESEF revenue', 'Found by the independent source validation: when both ifrs-full:Revenue and RevenueFromContractsWithCustomers are tagged the subset was used (46 of 1,470 stored filings understated; HDF 94%, IPH 69%, INTRUM 32%, FNM 29%, SBMO 14%, DOV 13%).', 46, 'FIXED in PR, awaiting owner OK', 'PR Y #172', 'tests/test_global_esef_credit_fields.py (2)')
dd('D14', 'info', 'Independent validation', 'Explained mismatches of the sample: (a) AKW total liabilities: the issuer tags Liabilities with the total-assets value; BIAP\'s guard derives assets minus equity (correct, the source tag is wrong); (b) 3 cross-currency P/E FX rates: BIAP converts EPS at the fiscal-year mean rate, the check used the price-date spot; (c) price differences of 2% (HELE, FLG): stored quote versus Yahoo close; EZGO 3x = a reverse split adjusted in Yahoo history.', '10 checks', 'NOT DEFECTS (explained)', '-', 'sheet Independent validation')
dd('D15', 'medium', 'Comparison coverage', '48% without a Comparison result: loss-making 34.7%, no peer benchmark 16.3% (835 stale peer scan, 204 no sector, 197 < 3 peers), no statements 5.9%, EPS missing 4.2%. P/S substitute for loss-makers and the supplement sector for 23 issuers are proposed.', 3635, 'IN PROGRESS', 'PR W #170, PR X #171 (awaiting owner OK)', 'tests/test_global_comparison_ps_substitute.py, tests/test_global_comparison_sector_supplement.py')
dd('D16', 'medium', 'Service memory', 'API MemoryPeak 655 MB: GET /global/recommendations decoded every stored summary of the market per request (+101 MB for 5 parallel calls; +65 MB after the fix).', 'service', 'FIXED in PR, awaiting owner OK', 'PR V #169', 'tests/test_decision_overlay.py (2)')
D.column_dimensions['D'].width = 90; D.column_dimensions['H'].width = 50
for row in D.iter_rows(min_row=2):
    for c in row: c.alignment = Alignment(wrap_text=True, vertical='top')
# ---- Summary after (counts + verified)
Su = wb.create_sheet('Summary after')
hdr(Su, ['Agent'] + VC + ['Execution failures', 'Independently VERIFIED', 'Executed only', 'Check failed', 'Coverage %'])
for a, n in AG:
    nn, c, cov, ver = stats(A, a, 'ALL'); rs = list(A.values())
    Su.append([n] + [c[x] for x in VC] + [sum(1 for r in rs if r['verdicts'][a][1] == 'AGENT_FAILURE'), ver, sum(1 for r in rs if r['verdicts'][a][0] == 'PASS' and not r['checks'].get(a, 0)),
                    sum(1 for r in rs if r['verdicts'][a][0] == 'FAIL' and r['verdicts'][a][1] != 'AGENT_FAILURE'), cov])
Su.column_dimensions['A'].width = 28
T = wb.create_sheet('Methodology')
for l in [f'BIAP agent validation, before vs after fixes. Report date {DATE}. Staging code commit {COMMIT}. Research tool, not investment advice.', '',
          'Before = offline staging re-analysis of the production data copy (code c40f1ed) re-judged with the corrected checker. After = the same copy with: SEC recovery of US statements (PR N), derived EPS (PR Q), ESEF re-read of 103 snapshots, universe filter fix (PR O), comparison label (PR P), Zmijewski spec (PR R). Staging only; production untouched.',
          'Verdicts: PASS, FAIL, NOT_APPLICABLE (model does not apply: financial institution, loss-making issuer for P/E, instrument excluded as not an ordinary operating equity), INSUFFICIENT_DATA (inputs missing; never filled by guessing).',
          'Verification column: VERIFIED = a figure was recomputed independently; EXECUTED ONLY = ranges/consistency only; CHECK FAILED; EXECUTION FAILURE; NO RESULT; NOT APPLICABLE.',
          'Independent source validation (sheet): sampled instruments per market compared with SEC XBRL facts, the stored original ESEF filing facts, Yahoo daily closes and Yahoo FX closes. NO_ORIGINAL_SOURCE = no original fact reachable for that source/period; it is never counted as a match.',
          'Not done: full-universe comparison with original filings (sample only); FX series other than the sampled pairs; re-estimation of Zmijewski coefficients.',
          'The staging analysis is offline: prices come from the stored market snapshot (mostly 2026-10-14); live-score columns are therefore indicative; official scan values are the stored production values of 2026-12-04.',
          'Sanitised research data only: tickers, names, ISINs, sectors, agent outputs and public source references. No credentials, no raw private records.']:
    T.append([l])
T.column_dimensions['A'].width = 170
os.makedirs(out, exist_ok=True); base = f'{out}/biap_agent_validation_after_fixes_{DATE}'
wb.save(base + '.xlsx')
with open(base + '.csv', 'w', newline='', encoding='utf-8') as f: w = csv.writer(f); w.writerow(H); w.writerows(data)
with open(base + '.sha256', 'w') as f:
    for e in ('xlsx', 'csv'): f.write(hashlib.sha256(open(f'{base}.{e}', 'rb').read()).hexdigest() + f'  biap_agent_validation_after_fixes_{DATE}.{e}\n')
print(len(data), base)
