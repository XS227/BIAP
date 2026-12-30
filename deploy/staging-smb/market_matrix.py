"""Read-only market search matrix against the BIAP Global API (public GET endpoints; no auth, nothing written).
Usage: python3 market_matrix.py [base]   default base https://biap.dadashi.no/global-api
For every configured exchange: one search by a representative ticker/name, status, latency, matches. Exit code 1 when any exchange fails to answer."""
import json, sys, time, urllib.request, urllib.parse

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://biap.dadashi.no/global-api").rstrip("/")
PROBES = {("US", "NASDAQ"): ["AMZN", "AAPL"], ("US", "NYSE"): ["ford"], ("SE", "NASDAQ_STOCKHOLM"): ["volvo"], ("GB", "LSE"): ["shell"], ("NO", "EURONEXT_OSLO"): ["equinor"],
          ("DK", "NASDAQ_COPENHAGEN"): ["novo"], ("FI", "NASDAQ_HELSINKI"): ["nokia"], ("DE", "XETRA"): ["siemens"], ("FR", "EURONEXT_PARIS"): ["total"], ("NL", "EURONEXT_AMSTERDAM"): ["asml"]}


def get(path, timeout=60):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"Accept": "application/json"}), timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, {}, time.time() - t
    except Exception as e:                                  # transport failure: reported with its type, never as an empty result
        return 0, {"error": f"{type(e).__name__}: {e}"}, time.time() - t


st, cj, _ = get("/global/countries")
rows, bad = [], 0
for c in (cj.get("countries") or []):
    for ex in (c.get("exchanges") or []):
        code = ex.get("code") or ex.get("exchange") or ex.get("id")
        for q in PROBES.get((c.get("country") or c.get("code"), code), [""]):
            s, j, dt = get(f"/global/instruments/{c.get('country') or c.get('code')}/{code}?" + urllib.parse.urlencode({"q": q, "limit": 5}))
            ok = s == 200 and "totalMatched" in j
            bad += 0 if ok else 1
            rows.append((c.get("country") or c.get("code"), code, q or "(list)", s, j.get("totalMatched"), round(dt, 2), "" if ok else j.get("error", "")))
print(f"{'country':8}{'exchange':24}{'query':10}{'status':8}{'matches':9}{'sec':7}note")
for r in rows:
    print(f"{r[0]:8}{r[1]:24}{r[2]:10}{r[3]:<8}{str(r[4]):9}{r[5]:<7}{r[6]}")
print(f"countries endpoint: {st}; checks: {len(rows)}; failed: {bad}")
sys.exit(1 if bad or st != 200 else 0)
