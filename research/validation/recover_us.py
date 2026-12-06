"""recover_us.py: isolated recovery of statements for US instruments that had none. Staging data copy only (never production).
Uses the fixed fundamentals providers over SEC (network), polite delay; persists normalized snapshots in the staging copy."""
import json, os, sys, time, glob
os.environ.update({'BIAP_GLOBAL_DATA_DIR': '/home/ubuntu/staging-validation-20261206/data', 'BIAP_SEC_USER_AGENT': 'BIAP-Global research bot', 'BIAP_GLOBAL_ONLINE_FIRST': '1'})
sys.path.insert(0, '/home/ubuntu/wt-stage2/analysis')
from global_markets.models import GlobalCompany
from global_markets.runtime import build_registry
reg = build_registry()
todo = []
for f in glob.glob('/home/ubuntu/staging-validation-20261206/verdicts/US__*.jsonl'):
    for l in open(f):
        r = json.loads(l); v = r['verdicts']['risk_agent']
        if v[0] == 'INSUFFICIENT_DATA' and ('no stored' in v[2].lower() or 'data not yet' in v[2].lower()): todo.append(r)
out = []
uni = {}
for r in todo:
    ex = r['exchange']
    if ex not in uni: uni[ex] = {i['ticker']: i for i in json.load(open(f'/var/lib/biap-global/universe/US/{ex}.json'))['instruments']}
for n, r in enumerate(todo):
    i = uni[r['exchange']].get(r['ticker'], {})
    seed = GlobalCompany(country='US', exchange=r['exchange'], mic_code=i.get('mic_code') or ('XNAS' if r['exchange'] == 'NASDAQ' else 'XNYS'), currency='USD',
                         ticker=r['ticker'], name=i.get('name') or r['info'].get('name') or r['ticker'], isin=i.get('isin'))
    rec = {'ticker': r['ticker'], 'exchange': r['exchange'], 'name': seed.name}
    try:
        c = reg.fundamentals('US', r['exchange']).enrich_fundamentals(seed)
        srcs = [s for s in c.sources if s.period_end]
        rec.update(ok=True, period_end=c.filing_period_end, provider=srcs[-1].provider if srcs else None, url=srcs[-1].source_url if srcs else None,
                   fields={k: getattr(c, k) for k in ('revenue', 'net_income', 'total_assets', 'total_liabilities', 'retained_earnings', 'operating_income', 'eps') if getattr(c, k) is not None},
                   derived=[k for k in ('eps_derived', 'operating_income_derived') if k in (c.raw_provider_fields or {})])
    except Exception as e:
        rec.update(ok=False, error=f'{type(e).__name__}: {str(e)[:300]}')
    out.append(rec)
    if n % 25 == 0: print(n, len(todo), flush=True); json.dump(out, open('/home/ubuntu/staging-validation-20261206/recovery_us.json', 'w'))
    time.sleep(0.4)
json.dump(out, open('/home/ubuntu/staging-validation-20261206/recovery_us.json', 'w'))
print('DONE', sum(1 for o in out if o['ok']), 'recovered of', len(out))
