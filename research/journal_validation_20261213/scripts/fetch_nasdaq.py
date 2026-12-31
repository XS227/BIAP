import csv, json, pathlib, sys, time, urllib.request, urllib.parse
out = pathlib.Path(sys.argv[2]); src = sys.argv[1]
rows = [r for r in csv.DictReader(open(src)) if r['venue'].startswith('US:') and r['status'] == 'PRICED' and r['duplicate_of_other_venue'] == 'False']
fails = 0
for r in rows:
    f = out / (r['ticker'].replace('/', '_') + '.json')
    if f.exists(): continue
    url = f"https://api.nasdaq.com/api/quote/{urllib.parse.quote(r['ticker'].replace('-', '.'))}/historical?assetclass=stocks&fromdate=2026-10-19&todate=2026-11-21&limit=100"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}), timeout=30) as resp:
            f.write_bytes(resp.read()); fails = 0
    except Exception as e:
        fails += 1
        if fails >= 8: print('stopping: repeated failures', e); break
    time.sleep(0.5)
print('files', len(list(out.glob('*.json'))), 'of', len(rows))
