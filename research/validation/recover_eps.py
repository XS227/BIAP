import json, os, sys, time, gzip, glob
os.environ.update({'BIAP_GLOBAL_DATA_DIR': '/home/ubuntu/staging-validation-20261206/data', 'BIAP_SEC_USER_AGENT': 'BIAP-Global research bot', 'BIAP_GLOBAL_ONLINE_FIRST': '1'})
sys.path.insert(0, '/home/ubuntu/wt-stage2/analysis')
from global_markets.models import GlobalCompany
from global_markets.runtime import build_registry
reg = build_registry(); todo = []
for f in glob.glob('raw2/US__*.jsonl.gz'):
    for l in gzip.open(f, 'rt'):
        x = json.loads(l)
        if x['analyze']['http'] != 200: continue
        co = x['analyze']['body']['company']
        if co.get('eps') is None and (co.get('net_income') or 0) > 0 and co.get('price'): todo.append((x['exchange'], x['ticker'], co.get('name'), co.get('isin')))
print(len(todo), flush=True); out = []
for n, (ex, t, nm, isin) in enumerate(todo):
    seed = GlobalCompany(country='US', exchange=ex, mic_code='XNAS' if ex == 'NASDAQ' else 'XNYS', currency='USD', ticker=t, name=nm or t, isin=isin)
    rec = {'ticker': t, 'exchange': ex}
    try:
        c = reg.fundamentals('US', ex).enrich_fundamentals(seed)
        rec.update(ok=True, eps=c.eps, derived='eps_derived' in (c.raw_provider_fields or {}), period=c.filing_period_end)
    except Exception as e: rec.update(ok=False, error=str(e)[:160])
    out.append(rec); time.sleep(0.4)
    if n % 25 == 0: print(n, flush=True)
json.dump(out, open('recover_eps.json', 'w')); print('DONE', sum(1 for o in out if o.get('eps') is not None), 'with EPS of', len(out))
