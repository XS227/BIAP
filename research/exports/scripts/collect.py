"""Read-only collector: stored scan ledger (copied sqlite) + cache-only /global/risk and /global/performance. Resumable.
Usage: collect.py <stop-HHMM-UTC>"""
import json, os, shutil, sqlite3, sys, time, zlib, urllib.request, urllib.error, datetime as dt
B = 'http://127.0.0.1:8091'; W = '/home/ubuntu/claude-tmpdir/export-work'; OUT = W + '/rows.jsonl'
MARKETS = [('US','NASDAQ'),('US','NYSE'),('GB','LSE'),('IT','EURONEXT_MILAN'),('SE','NASDAQ_STOCKHOLM'),('NO','EURONEXT_OSLO'),
           ('DE','XETRA'),('DE','FRANKFURT'),('FR','EURONEXT_PARIS'),('NL','EURONEXT_AMSTERDAM'),('FI','NASDAQ_HELSINKI'),('ES','BME_MADRID')]
stop = sys.argv[1]
def post(path, body):
    r = urllib.request.Request(B + path, json.dumps(body).encode(), {'content-type': 'application/json'}); t = time.monotonic()
    try:
        with urllib.request.urlopen(r, timeout=60) as x: c, raw = x.status, x.read()
    except urllib.error.HTTPError as e: c, raw = e.code, e.read()
    except Exception as e: return 0, {'detail': f'{type(e).__name__}: {e}'}, time.monotonic() - t
    try: d = json.loads(raw)
    except ValueError: d = {}
    return c, d if isinstance(d, dict) else {}, time.monotonic() - t
done = set()
if os.path.exists(OUT):
    for l in open(OUT):
        try: x = json.loads(l); done.add((x['country'], x['exchange'], x['ticker']))
        except ValueError: pass
out = open(OUT, 'a'); slow = 0; n = 0
for c, e in MARKETS:
    src = f'/var/lib/biap-global/analysis-ledger/{c}__{e}.sqlite3'; dst = f'{W}/{c}__{e}.sqlite3'
    for suf in ('', '-wal', '-shm'):
        if os.path.exists(src + suf): shutil.copy2(src + suf, dst + suf)
    db = sqlite3.connect(dst); db.row_factory = sqlite3.Row
    led = {r['ticker']: r for r in db.execute('select * from ledger')}
    uni = json.load(open(f'/var/lib/biap-global/universe/{c}/{e}.json')).get('instruments', [])
    tickers = []; seen = set()
    for i in uni:
        t = i.get('ticker')
        if t and t not in seen: seen.add(t); tickers.append((t, i))
    for t, r in led.items():
        if t not in seen and r['in_universe']: seen.add(t); tickers.append((t, {}))
    for t, inst in tickers:
        if (c, e, t) in done: continue
        if dt.datetime.utcnow().strftime('%H%M') >= stop and dt.datetime.utcnow().strftime('%H%M') < '1200': print('STOP time reached'); sys.exit(0)
        body = {'country': c, 'exchange': e, 'ticker': t}
        r = led.get(t); res = None
        if r is not None and r['result']:
            try: res = json.loads(zlib.decompress(r['result']))
            except Exception: res = None
        cr, rk, tr = post('/global/risk', body); time.sleep(0.03)
        cp, pf, tp = post('/global/performance', body); time.sleep(0.03)
        if tr > 5 or tp > 5: slow += 1
        row = {'country': c, 'exchange': e, 'ticker': t, 'inst': {k: inst.get(k) for k in ('name', 'isin', 'sector', 'currency') if k in inst},
               'ledger': None if r is None else {k: r[k] for k in ('name', 'status', 'call', 'score', 'confidence', 'evidence_status', 'analyzed_at', 'financial_complete', 'in_universe')},
               'res': None if res is None else {k: res.get(k) for k in ('isin', 'currency', 'decisionConfidence', 'signals', 'distress', 'fundamentalEvidence', 'company', 'evidence', 'analyzedAt', 'name')},
               'risk': rk if cr == 200 else {'http': cr}, 'perf': pf if cp == 200 else {'http': cp}, 'sec': [round(tr, 2), round(tp, 2)]}
        out.write(json.dumps(row, default=str) + '\n'); n += 1
        if n % 200 == 0:
            out.flush(); print(c, e, n, flush=True)
            import subprocess
            mc = int(subprocess.run(['systemctl','show','biap-global','-p','MemoryCurrent','--value'],capture_output=True,text=True).stdout.strip() or 0)/1e6
            print('mem MB', round(mc), flush=True)
            if mc > 650: print('ABORT: service memory above 650 MB'); sys.exit(2)
        if slow > 20: print('ABORT: too many slow calls'); out.flush(); sys.exit(2)
out.flush(); print('DONE', n)
