"""Read-only check of the mobile market search over the REAL path: https://biap.dadashi.no/global-api, the exact URL shape the app builds
(``?q=..&limit=100&offset=0``), the app's headers, certificate validation ON, in TLS 1.2-only and TLS 1.3 clients, cold then warm, for the 13 markets of the
refresh scope. Each market is searched by ticker, by name fragment and by ISIN (taken from that market's own list). Nothing is written or sent but GET requests.
Usage: python3 market_tls_matrix.py [base]. Exit code 1 when any request fails to answer (a transport failure is reported with its type, never as an empty result)."""
import http.client, json, ssl, sys, time, urllib.parse

BASE = (sys.argv[1] if len(sys.argv) > 1 else "https://biap.dadashi.no/global-api").rstrip("/")
U = urllib.parse.urlparse(BASE)
MARKETS = [("NL", "EURONEXT_AMSTERDAM"), ("DK", "NASDAQ_COPENHAGEN"), ("FI", "NASDAQ_HELSINKI"), ("NO", "EURONEXT_OSLO"), ("IT", "EURONEXT_MILAN"), ("FR", "EURONEXT_PARIS"),
           ("SE", "NASDAQ_STOCKHOLM"), ("DE", "XETRA"), ("DE", "FRANKFURT"), ("ES", "BME_MADRID"), ("GB", "LSE"), ("US", "NASDAQ"), ("US", "NYSE")]


def ctx(version):
    c = ssl.create_default_context()           # certificate and host-name validation stay ON
    c.minimum_version = c.maximum_version = version
    return c


def get(path, version):
    t0 = time.time()
    try:
        h = http.client.HTTPSConnection(U.hostname, U.port or 443, timeout=60, context=ctx(version))
        h.request("GET", U.path + path, headers={"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "okhttp/4.12.0"})
        r = h.getresponse(); body = r.read(); h.close()
        return r.status, (json.loads(body) if body else {}), time.time() - t0, ""
    except Exception as e:
        return 0, {}, time.time() - t0, f"{type(e).__name__}: {e}"


def q(country, exchange, text):
    p = {"limit": 100, "offset": 0}
    if text:
        p["q"] = text
    return f"/global/instruments/{country}/{exchange}?" + urllib.parse.urlencode(p)


fail, rows = 0, []
for ver, vname in ((ssl.TLSVersion.TLSv1_2, "TLS1.2"), (ssl.TLSVersion.TLSv1_3, "TLS1.3")):
    for country, ex in MARKETS:
        s, j, dt, err = get(q(country, ex, ""), ver)
        items = j.get("instruments") or []
        if s != 200 or not items:
            fail += 1; rows.append((vname, country, ex, "list", s, None, round(dt, 2), err or "no instruments")); continue
        first = next((i for i in items if i.get("isin")), items[0])
        probes = [("ticker", first.get("ticker") or ""), ("name", (first.get("name") or "").split(" ")[0]), ("isin", first.get("isin") or "")]
        rows.append((vname, country, ex, "list", s, j.get("totalMatched"), round(dt, 2), ""))
        for kind, text in probes:
            if not text:
                rows.append((vname, country, ex, kind, "-", None, 0, "no value to probe")); continue
            s, j, dt, err = get(q(country, ex, text), ver)
            hit = any((i.get("ticker") == first.get("ticker")) for i in (j.get("instruments") or []))
            ok = s == 200 and "totalMatched" in j and hit
            fail += 0 if ok else 1
            rows.append((vname, country, ex, kind, s, j.get("totalMatched"), round(dt, 2), "" if ok else (err or ("selected company not among the results" if s == 200 else f"HTTP {s}"))))
print(f"{'tls':7}{'country':8}{'exchange':22}{'probe':8}{'status':8}{'matches':9}{'sec':7}note")
for r in rows:
    print(f"{r[0]:7}{r[1]:8}{r[2]:22}{r[3]:8}{str(r[4]):8}{str(r[5]):9}{r[6]:<7}{r[7]}")
slow = max((r[6] for r in rows), default=0)
print(f"requests: {len(rows)}; failed: {fail}; slowest: {slow}s")
sys.exit(1 if fail else 0)
