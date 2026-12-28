# Phone test of the small-company screens (test instance only)

Short answer: **yes, use the web version of the app in the phone's browser, through a Termius port forward.** Nothing is opened to the internet, nothing touches production, and no token is typed or stored on the phone.

Why not the others: the phone app (Expo Go or an APK) would need a build that points at the test instance and a login token inside the app, and the test instance listens on loopback only. The web version avoids both. (Expo tunnel works too, but it needs a new dev build and puts the token in the app.)

## What is running (started by me, not systemd)
| Part | Address on the server | Pid file |
|---|---|---|
| Test API (`SMB_MODULES_ENABLED=1`, auth required) | `127.0.0.1:8301` | `~/biap-smb-staging/staging.pid` |
| Web app + proxy (`deploy/staging-smb/serve_web.py`) | `127.0.0.1:8302` | `~/biap-smb-staging/web.pid` |

The proxy serves the exported app (`~/biap-smb-staging/web-dist`, built in preview mode with the API base `http://localhost:8302`) and forwards `/global/*` to the test API. It **adds the bearer token itself** from `~/biap-smb-staging/secrets/tester.token` (mode 600), so the token is not in the web bundle and you never enter it. Directly on 8301 without a token the answer is 401. Both listen on 127.0.0.1 only.

## Steps (Termius, about 3 minutes)
1. In Termius open your server host → **Port Forwarding** → **New rule** → type **Local**.
   Local port `8302`, bind address `127.0.0.1` (or `localhost`), destination host `127.0.0.1`, destination port `8302`. Attach the rule to your server host.
2. Start the rule (keep Termius open; if the phone kills Termius in the background the page stops answering, just start the rule again).
3. Open the phone browser and go to `http://localhost:8302` (use `localhost`, not another name: the app was built for that address).
4. The app opens without a login screen (preview mode). Go to **More** → three rows "My Company: …" appear. If they do not, the tunnel is not running: open `http://localhost:8302/global/smb/spec` — you should see JSON.

If the browser refuses plain http to localhost, use Chrome (Android) or Safari (iPhone); both allow `http://localhost`.

## Where the app gets address and token
* Address: built into the web bundle (`http://localhost:8302`). To change it, rebuild: `cd mobile-global && EXPO_PUBLIC_BIAP_GLOBAL_PREVIEW=1 EXPO_PUBLIC_BIAP_GLOBAL_API_BASE=http://localhost:8302 npx expo export --platform web --output-dir ~/biap-smb-staging/web-dist`.
* Token: nowhere on the phone. File on the server: `~/biap-smb-staging/secrets/tester.token` (valid 7 days from creation; renew with `python deploy/staging-smb/mint_token.py tester`, then restart the proxy with `kill $(cat ~/biap-smb-staging/web.pid)` and `python3 deploy/staging-smb/serve_web.py ~/biap-smb-staging/web-dist 8302 &`).
* All data you enter belongs to the test customer `tester` and is stored encrypted in `~/biap-smb-staging/data`.

## 10-minute test
Sample files are served from the same address: `http://localhost:8302/samples/<name>` (risk.csv, kpi.csv, pricing.csv, unit_economics.csv, voc.csv, journey.csv, behavior.csv, campaign.csv, governance.csv, BIAP_SMB_templates.xlsx). On the phone: open the link → download → they land in Downloads.

1. **Manual form (2 min):** More → My Company: Data → module **Risk**. Enter two periods, e.g. 2025 and 2024, currency NOK: current assets 950000 / 880000, current liabilities 620000 / 600000, retained earnings 410000 / 330000, operating income 260000 / 210000, total assets 2100000 / 1980000, total liabilities 1250000 / 1210000, total equity 850000 / 770000, revenue 3400000 / 3050000. Save. Try a wrong value (letters in a number) and check that the field is marked and nothing is saved.
2. **Upload (3 min):** download `risk.csv` (same numbers as above), choose it with the file picker in the same screen, check the preview, save. Repeat with `kpi.csv`. Excel: `BIAP_SMB_templates.xlsx` (first sheet is read). PDF: pick any annual-report or accounts PDF; the app shows the figures it found, **nothing is calculated until you tick "I checked these" and confirm.**
3. **Results (2 min):** More → My Company: Results → **Risk**: expect Altman Z″ 3.21 (2025) and 2.85 (2024), zone **safe**, with the ratios under it (liquidity, equity ratio, interest cover where the data allows). Open KPI and Pricing / Unit economics if you uploaded them.
4. **Accounting connection (2 min):** More → My Company: Accounting. You see Tripletex, Fiken, Fortnox, e-conomic, each "not set up on the server yet" (no provider keys exist on the test instance). That is the expected result: it proves the page and the refusal. A real connection test needs provider keys: see "When I create keys" in `NIGHT_REPORT_20261228.md`.
5. **Clean up:** the Data screen has a delete action per module; or ask me to clear `tester`.

Known limits: only English texts (no/sv/da fall back to English); on the web version the file picker and the PDF flow depend on the phone browser (if a picker does not open, test the upload from a computer with the same tunnel); the screens have not been run on a real phone before this test, so report anything odd with a screenshot.

## If something needs to be opened to the outside (I did not do it)
You do not need it for this test. For reference, direct access without Termius would mean opening a public port (for example 8302) in the server firewall and putting the proxy on `0.0.0.0`. Risk: the proxy adds the token for **every** visitor, so anyone who finds the port would get full access to the test customer's data and to the test API, over plain http. Do not do that without a login in front of the proxy and https. An Expo `--tunnel` (public ngrok URL) has the same weakness for the dev bundle. The SSH forward is the safe route.

## Stop
`kill $(cat ~/biap-smb-staging/web.pid)` for the proxy and `deploy/staging-smb/stop.sh` for the API. Nothing else was started.
