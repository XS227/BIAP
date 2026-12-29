import json, os, sys
for n in ('BIAP_GLOBAL_ONLINE_FIRST','DECISION_MODE','BIAP_INVESTMENT_SCOPE','DECISION_LOGIC_VERSION','BIAP_GLOBAL_RANKING_MARKETS'):
    v=[l.split('=',1)[1].strip() for l in open('/home/ubuntu/biap-global/BIAP/analysis/.env.global') if l.startswith(n+'=')]
    if v: os.environ[n]=v[0]
os.environ['BIAP_GLOBAL_DATA_DIR']='/home/ubuntu/staging-validation-20261206/data'
sys.path.insert(0,'/home/ubuntu/wt-stage2/analysis')
from global_markets import decision_overlay as do
out={}
for c,e in [('US','NASDAQ'),('US','NYSE'),('GB','LSE'),('IT','EURONEXT_MILAN'),('SE','NASDAQ_STOCKHOLM'),('NO','EURONEXT_OSLO'),('DE','XETRA'),('DE','FRANKFURT'),('FR','EURONEXT_PARIS'),('NL','EURONEXT_AMSTERDAM'),('FI','NASDAQ_HELSINKI'),('ES','BME_MADRID')]:
    v=do.market_view(c,e); out[f'{c}:{e}']={t:{'tier':x.get('tier'),'blockingGate':(x.get('blockingGate') or {}).get('code') if isinstance(x.get('blockingGate'),dict) else None} for t,x in v.items()}
    print(c,e,len(v),sorted({x['tier'] for x in out[f'{c}:{e}'].values()}))
json.dump(out,open('tiers.json','w'))
