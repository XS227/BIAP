"""valrun.py <country> <exchange> [stop-HHMM]: offline staging re-analysis of every instrument of one market.
Calls staging (127.0.0.1:8197) /global/analyze, /global/risk, /global/performance. Resumable. Stores raw JSON (gz jsonl)."""
import gzip, json, os, sys, time, urllib.request, urllib.error, datetime as dt
B = 'http://127.0.0.1:8197'; D = '/home/ubuntu/staging-validation-20261206'
c, e = sys.argv[1], sys.argv[2]; stop = sys.argv[3] if len(sys.argv) > 3 else None
out = f'{D}/raw2/{c}__{e}.jsonl.gz'; os.makedirs(f'{D}/raw2', exist_ok=True)
def post(path, body):
    r = urllib.request.Request(B + path, json.dumps(body).encode(), {'content-type': 'application/json'}); t = time.monotonic()
    try:
        with urllib.request.urlopen(r, timeout=180) as x: code, raw = x.status, x.read()
    except urllib.error.HTTPError as ex: code, raw = ex.code, ex.read()
    except Exception as ex: return 0, {'detail': f'{type(ex).__name__}: {ex}'}, round(time.monotonic() - t, 2)
    try: d = json.loads(raw)
    except ValueError: d = {'detail': raw[:300].decode('utf-8', 'replace')}
    return code, d if isinstance(d, dict) else {'value': d}, round(time.monotonic() - t, 2)
def allowed():
    n = dt.datetime.now(dt.timezone.utc); t = n.strftime('%H%M')
    if t >= '2230' or t < '0200' or '0500' <= t < '0515': return False
    if n.weekday() < 5 and ('1700' <= t < '1910' or '2115' <= t < '2215'): return False
    return True
def guard_mem():
    # staging only: restart the staging server when it grows past 1.5 GB (never touches production)
    import subprocess
    p = subprocess.run("ps -o rss= -p $(pgrep -f 'staging_offline_server.py --port 8197' | head -1)", shell=True, capture_output=True, text=True).stdout.strip()
    if p and int(p) > 1_500_000:
        subprocess.run("pkill -f 'staging_offline_server.py --port 8197'", shell=True); time.sleep(3)
        subprocess.Popen("nohup systemd-run --user --scope -q -p MemoryMax=2G nice -n 10 /home/ubuntu/staging-validation-20261206/run-staging2.sh >> /home/ubuntu/staging-validation-20261206/server.log 2>&1 &", shell=True)
        time.sleep(20); print('staging server restarted (memory)', flush=True)
done = set()
if os.path.exists(out):
    try:
        for l in gzip.open(out, 'rt'):
            try: done.add(json.loads(l)['ticker'])
            except ValueError: pass
    except EOFError: pass
uni = json.load(open(f'/var/lib/biap-global/universe/{c}/{e}.json')).get('instruments', [])
tick = []; seen = set()
for i in uni:
    t = i.get('ticker')
    if t and t not in seen: seen.add(t); tick.append(t)
f = gzip.open(out, 'at'); n = 0
for t in tick:
    if t in done: continue
    while not allowed(): time.sleep(60)
    guard_mem()
    body = {'country': c, 'exchange': e, 'ticker': t}
    ca, a, ta = post('/global/analyze', body); cr, r, tr = post('/global/risk', body); cp, p, tp = post('/global/performance', body)
    f.write(json.dumps({'country': c, 'exchange': e, 'ticker': t, 'analyze': {'http': ca, 'sec': ta, 'body': a}, 'risk': {'http': cr, 'sec': tr, 'body': r},
                        'perf': {'http': cp, 'sec': tp, 'body': p}}, default=str) + '\n'); n += 1
    if n % 50 == 0: f.flush(); print(c, e, n, len(tick), flush=True)
f.close(); print('DONE', c, e, n, len(tick))
