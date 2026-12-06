"""indep_validate.py <raw-dir> <out.json> [per_market=10]: compare BIAP inputs with ORIGINAL sources for a documented sample of every market.
 US: SEC XBRL companyconcept (10-K / 20-F / 40-F facts, same fiscal period end).  EU: the stored ORIGINAL ESEF/OAM filing facts (the filing itself, not BIAP's normalizer).
 Prices: Yahoo daily close on BIAP's price date. FX: Yahoo FX close on the price date versus the rate implied by BIAP's cross-currency P/E.
Sample per market: instruments with PASS, INSUFFICIENT_DATA and failed/N-A results (deterministic order). Read-only. External calls are throttled."""
import gzip, hashlib, json, os, sys, time, urllib.request, urllib.error, datetime as dt, glob, random
sys.path.insert(0, '/home/ubuntu/wt-stage2/analysis')
raw_dir, out_f = sys.argv[1], sys.argv[2]; PER = int(sys.argv[3]) if len(sys.argv) > 3 else 10
os.environ.setdefault('BIAP_GLOBAL_DATA_DIR', '/home/ubuntu/staging-validation-20261206/data')
UA = {'User-Agent': 'BIAP-Global research bot', 'Accept': 'application/json'}
def get(u, hdr=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=hdr or UA), timeout=40) as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, None
    except Exception: return 0, None
SEC_TAGS = {'total_assets': ['Assets'], 'total_liabilities': ['Liabilities'], 'net_income': ['NetIncomeLoss', 'ProfitLoss'],
            'revenue': ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet'], 'retained_earnings': ['RetainedEarningsAccumulatedDeficit'],
            'current_assets': ['AssetsCurrent'], 'current_liabilities': ['LiabilitiesCurrent']}
IFRS_TAGS = {'total_assets': 'ifrs-full:Assets', 'total_liabilities': 'ifrs-full:Liabilities', 'net_income': 'ifrs-full:ProfitLoss', 'revenue': 'ifrs-full:Revenue',
             'retained_earnings': 'ifrs-full:RetainedEarnings', 'current_assets': 'ifrs-full:CurrentAssets', 'current_liabilities': 'ifrs-full:CurrentLiabilities'}
SUFFIX = {('US', 'NASDAQ'): '', ('US', 'NYSE'): '', ('GB', 'LSE'): '.L', ('IT', 'EURONEXT_MILAN'): '.MI', ('SE', 'NASDAQ_STOCKHOLM'): '.ST', ('NO', 'EURONEXT_OSLO'): '.OL',
          ('DE', 'XETRA'): '.DE', ('DE', 'FRANKFURT'): '.F', ('FR', 'EURONEXT_PARIS'): '.PA', ('NL', 'EURONEXT_AMSTERDAM'): '.AS', ('FI', 'NASDAQ_HELSINKI'): '.HE', ('ES', 'BME_MADRID'): '.MC'}
_cik = {}
def cik_of(t):
    if not _cik:
        c, d = get('https://www.sec.gov/files/company_tickers.json')
        for v in (d or {}).values(): _cik.setdefault(v['ticker'].upper(), v['cik_str'])
    return _cik.get(t.upper().replace('.', '-')) or _cik.get(t.upper())
def sec_value(cik, field, end):
    for tag in SEC_TAGS[field]:
        for tax in ('us-gaap', 'ifrs-full'):
            time.sleep(0.12); c, d = get(f'https://data.sec.gov/api/xbrl/companyconcept/CIK{int(cik):010d}/{tax}/{tag}.json')
            if not d: continue
            for unit, rows in d['units'].items():
                if '/' in unit or unit == 'shares': continue
                for r in rows:
                    if r.get('end') == end and r.get('form') in ('10-K', '10-K/A', '20-F', '20-F/A', '40-F', '40-F/A') and (r.get('fp') in (None, 'FY') or field in ('total_assets', 'total_liabilities', 'retained_earnings', 'current_assets', 'current_liabilities')):
                        return float(r['val']), f'SEC {tax}:{tag} {r["form"]} filed {r.get("filed")} accn {r.get("accn")}'
    return None, None
def esef_value(doc, field, end):
    from global_markets.oam_esef import OAMHttp
    p = OAMHttp.cache_dir() / 'packages' / (hashlib.sha256(str(doc).encode()).hexdigest() + '.json')
    try: facts = json.load(open(p))['facts']
    except Exception: return None, None
    tag = IFRS_TAGS[field]
    for f in facts:
        d = f.get('dimensions') or {}
        if d.get('concept') != tag or {k for k in d if k not in ('concept', 'entity', 'period', 'unit')}: continue
        per = d.get('period', '')
        if (field in ('net_income', 'revenue') and per.endswith(end[:10]) and '/' in per) or (field not in ('net_income', 'revenue') and per == end):
            try: return float(f['value']), f'original ESEF filing {doc} {tag}'
            except ValueError: pass
    return None, None
def yahoo_close(sym, date):
    t0 = int(dt.datetime.fromisoformat(date).replace(tzinfo=dt.timezone.utc).timestamp()) - 4 * 86400; t1 = t0 + 9 * 86400
    time.sleep(0.4); c, d = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={t0}&period2={t1}&interval=1d', {'User-Agent': 'Mozilla/5.0'})
    try:
        r = d['chart']['result'][0]; off = r['meta'].get('gmtoffset', 0)
        rows = {(dt.datetime.fromtimestamp(t, dt.timezone.utc) + dt.timedelta(seconds=off)).date().isoformat(): v for t, v in zip(r['timestamp'], r['indicators']['quote'][0]['close']) if v is not None}
        return rows.get(date), r['meta'].get('currency')
    except Exception: return None, None
def rel(a, b): return abs(a - b) / max(abs(b), 1e-9)
random.seed(20261206); sample = []
for f in sorted(glob.glob(raw_dir + '/*.jsonl.gz')):
    rows = [json.loads(l) for l in gzip.open(f, 'rt')]
    def cls(x):
        if x['analyze']['http'] != 200: return 'fail'
        r = x['risk']['body']; p = x['perf']['body']
        if r.get('status') == 'NOT_APPLICABLE': return 'na'
        if r.get('level') is None: return 'insufficient'
        return 'pass' if x['perf']['http'] == 200 and p.get('absoluteLevel') else 'partial'
    by = {}
    for x in rows: by.setdefault(cls(x), []).append(x)
    pick = []
    for k, n in (('pass', PER - 4), ('insufficient', 3), ('fail', 1), ('na', 1), ('partial', 1)):
        arr = sorted(by.get(k, []), key=lambda x: x['ticker']); random.shuffle(arr); pick += [(k, x) for x in arr[:n]]
    sample += pick[:PER + 1]
out = []
for kind, x in sample:
    rec = {'market': f"{x['country']}:{x['exchange']}", 'ticker': x['ticker'], 'class': kind, 'checks': []}
    a = x['analyze']['body'] if x['analyze']['http'] == 200 else None
    if not a: rec['note'] = f"analysis failed (HTTP {x['analyze']['http']}): no BIAP inputs to compare"; out.append(rec); continue
    co = a['company']; end = co.get('filing_period_end'); rp = co.get('raw_provider_fields') or {}
    rec.update(name=co.get('name'), period_end=end, currency=co.get('currency'), reporting_currency=co.get('reporting_currency'))
    provs = ' '.join(s['provider'] for s in co['sources'] if s.get('period_end'))
    for field in SEC_TAGS:
        bv = co.get(field)
        if bv is None or not end: continue
        sv = src = None
        if x['country'] == 'US' and ('sec-edgar' in provs):
            cik = rp.get('sec_cik') or cik_of(x['ticker'])
            if cik: sv, src = sec_value(cik, field, end)
        elif x['country'] != 'US' and rp.get('oam_document_id') and 'esef' in provs:
            sv, src = esef_value(rp['oam_document_id'], field, end)
        if sv is None: rec['checks'].append({'check': field, 'biap': bv, 'result': 'NO_ORIGINAL_SOURCE', 'detail': 'no original filing fact reachable for this source/period (' + (provs[:60] or 'no official source') + ')'}); continue
        d = rel(bv, sv); rec['checks'].append({'check': field, 'biap': bv, 'source': sv, 'diff_pct': round(100 * d, 3), 'result': 'MATCH' if d <= 0.005 else 'MISMATCH', 'detail': src})
    px, pdate = co.get('price'), (co.get('price_observed_at') or '')[:10]
    if px and pdate:
        sym = x['ticker'].replace('.', '-') + SUFFIX.get((x['country'], x['exchange']), '')
        yc, ycur = yahoo_close(sym, pdate)
        if yc is None: rec['checks'].append({'check': 'price', 'biap': px, 'result': 'NO_ORIGINAL_SOURCE', 'detail': f'no Yahoo close for {sym} on {pdate}'})
        else:
            scale = 100.0 if ycur in ('GBp', 'GBX') else 1.0
            d = rel(px, yc / scale); rec['checks'].append({'check': 'price', 'biap': px, 'source': yc / scale, 'diff_pct': round(100 * d, 3), 'result': 'MATCH' if d <= 0.01 else 'MISMATCH', 'detail': f'Yahoo daily close {sym} {pdate} ({ycur})'})
    eps, pe, cur, rcur = co.get('eps'), co.get('pe'), co.get('currency'), co.get('reporting_currency')
    if eps and pe and px and cur and rcur and cur != rcur and eps > 0 and pdate:
        implied = px / (pe * eps)
        pair = f'{rcur}{cur}=X'; yc, _ = yahoo_close(pair, pdate)
        if yc: d = rel(implied, yc); rec['checks'].append({'check': 'fx_in_cross_currency_pe', 'biap': implied, 'source': yc, 'diff_pct': round(100 * d, 3), 'result': 'MATCH' if d <= 0.03 else 'MISMATCH', 'detail': f'Yahoo {pair} close {pdate}; BIAP P/E {pe:.2f} = price / (EPS x fx)'})
    out.append(rec)
    if len(out) % 10 == 0: json.dump(out, open(out_f, 'w'))
json.dump(out, open(out_f, 'w')); print('DONE', len(out), 'instruments;', sum(len(r['checks']) for r in out), 'checks')
