# Android test build 0.3.29 (versionCode 32), My Company included

* **APK (Samsung/Android, installable):** https://expo.dev/artifacts/eas/bUzhj_nA0DXosQ5OYbIyp5vGge1tKbAwWW3-T0-o4P0.apk
  Build page (needs the Expo account `nasrinx`): https://expo.dev/accounts/nasrinx/projects/biap-global/builds/18c1631f-4ef4-4519-b9b2-ed6582c05d1e
  "Private" means an unguessable link, not a login: anyone who has the link can download. It contains no token, key or address of the test server. Package `com.biap.global`, same signing key as the earlier builds (EAS-managed), so it installs over the current app.
* Built from commit `20fe08c9` of `feat/smb-nordic-20261228` with the EAS profile `smb-test` (internal APK). Not published, not merged, the download route of the main site is untouched.
* Content: all earlier market features unchanged, plus My Company (manual entry, CSV/Excel/PDF with confirmation, results with Altman Z″ and ratios, KPI and the other SMB modules, accounting connections, read-only).
* Checks before the build: `tsc` 0 errors, mobile tests 105/105. Not run on a physical phone by me.

## How the test build reaches the test backend (no Termius, no token inside the APK)
In the test build (`EXPO_PUBLIC_SMB_TEST_BUILD=1`, only in profile `smb-test`) More shows **My Company: test server**. You type the test server's https address and a test token there once. They are stored in the app's private storage, are used only for the My Company calls and are never sent to the normal server. The normal profiles do not show this row and ignore the setting.

## What is still missing: a public HTTPS address (I did not create it, reason below)
The test backend runs only on `127.0.0.1:8301` and rejects every call without a valid bearer token (401). The app can reach it from the phone only through a public https URL, and that needs a change to the server's main web server configuration (nginx for the production domain, or a new DNS name plus a new certificate). You asked me not to touch the main service, so I stopped there.
Smallest change (for you to apply, about 6 lines inside the existing `server { listen 443 ssl … }` of the production site):
```
location ^~ /smb-test/ {
    proxy_pass http://127.0.0.1:8301/;
    proxy_set_header Host $host;
    client_max_body_size 12m;          # PDF/Excel uploads
    proxy_read_timeout 120s;           # PDF reading can run OCR
}
```
then `nginx -t && systemctl reload nginx`. The address typed in the app is then `https://<production-domain>/smb-test`. Authentication is the test API itself: no valid token, no data (401), tokens are short-lived (7 days) and bound to the test customer `tester`. Risks: (1) the test API becomes reachable from the internet, so keep `SMB_MODULES_ENABLED` test data free of real customer data; (2) anyone who gets the token can read/write the test customer's data until it expires; (3) a mistake in the nginx file affects the production site (hence `nginx -t` first). To remove it: delete the block and reload. Make a token on the server with `python deploy/staging-smb/mint_token.py tester` (file `~/biap-smb-staging/secrets/tester.token`; send it to the phone through a private channel, never in chat history that others can read).
Alternative without touching nginx: a separate DNS name with its own certificate and its own small nginx site; same risks, more setup.

## Install and test
1. Open the APK link on the phone, allow "install unknown apps" for the browser, install.
2. More → My Company: test server → address + token → Save and check (it must say Connected).
3. Then follow the 10-minute test in `docs/PHONE_TEST_GUIDE_20261228.md` (steps 1–4; the sample files can be downloaded through the Termius web proxy or copied from the repo `docs/smb/templates`).

---
# Update: separate test app "BIAP Global Test" (installs next to the main app)

**Why "App not installed" happened with the first APK:** it was built for the main package `com.biap.global`. The public app on the phone is signed with certificate `fac61745…3b9c`; the EAS keystore for that package signs with `052dde68…d6b9`. Android refuses an update whose signer differs from the installed app (versionCode was not the problem: 32 is above the 31 in the repo). So that APK can only replace the public app after uninstalling it, which you must not need.

**New build (profile `smb-test`, variant `smbtest`, commit in this branch):**
* Package `com.biap.global.smbtest`, name **BIAP Global Test**, same BIAP logo, own link scheme `biapglobaltest`, version 0.3.29 (versionCode 32). Different package ⇒ installs beside the main app; its own data, its own login state.
* Own signing key (created by EAS for this package): certificate SHA-256 `f64f6891af71337adbf3e64da82c40044f1baf53897c48a8a946c1a0df7425be`. Checked with `deploy/staging-smb/apk_info.py`: zip intact, signature scheme v2 present, manifest holds the new package name. (The signature maths themselves were not verified: `apksigner` is not on the server.)
* **Download:** https://expo.dev/artifacts/eas/Jc11hC6-5Z9emNzwpHk921ZGLQ9kULj9OfUJHeTsJ_A.apk  (build `172b72ea-34b2-4add-9547-3292abee7236`; downloaded and read by me: HTTP 200, 129,751,296 bytes).
* No token in the APK. Secure connection to the test backend still needs the public HTTPS address described above (nginx change that I did not make); until then use the Termius web test. The main service, the market caches and Research are untouched; nothing merged.

---
# Status of the HTTPS connection (checked 2026-12-28)
* **Not active.** `https://<production-domain>/smb-test/...` answers 404 (no route exists). The test API listens on `127.0.0.1:8301` only.
* **I cannot enable it:** adding the route needs a change in the root-owned nginx configuration (and the certificates are root-readable only); I have no root and did not work around that. Ready-to-apply block: `deploy/staging-smb/nginx-smb-test.conf.example` (apply with `nginx -t && systemctl reload nginx`).
* **After it is applied**, the address to type in *Test server* is `https://<production-domain>/smb-test` (no trailing slash), and the token is read in Termius with `cat ~/biap-smb-staging/secrets/tester.token` (long-press to copy; paste it into the app's token field). A new token: `python deploy/staging-smb/mint_token.py tester`. I will then test the public address end to end.
* Sample files and expected numbers: `docs/smb/samples/README.md`.

---
# Enabling HTTPS for /smb-test/ (to be run by you as root; I did not run it)
```
sudo -i       # or log in as root
bash /home/ubuntu/wt-smb-nordic/deploy/staging-smb/enable-https-route.sh
```
What it does, in order: checks that the anchor line exists exactly once and that the test API answers on 127.0.0.1:8301; **backs up** `/etc/nginx/sites-enabled/biap-dadashi` to `/root/nginx-backups/biap-dadashi.<UTC time>`; inserts one marked `location ^~ /smb-test/` block (15 lines) in front of the `# BIAP_GLOBAL_API_ROUTE` comment of the TLS server block; runs `nginx -t`; **only if it passes** runs `systemctl reload nginx` (no restart); if it fails it restores the backup and does not reload; then runs the checks:
* no token → **401** (from nginx), wrong or expired token → **401** (from the API), valid token (read from `~/biap-smb-staging/secrets/tester.token`, never printed) → **200**, and `/global/` of the main site still answers.
Nothing else in the file changes. The script is repeatable (it detects its own markers). Re-run only the checks: `bash …/enable-https-route.sh check`. **Undo:** `bash …/enable-https-route.sh rollback` (restores the newest backup, `nginx -t`, reload).
The block holds no token. Not covered: rate limiting (needs a zone in the `http` context); the 7-day token expiry and the API's own 401 are the access control. Address for the app: `https://biap.dadashi.no/smb-test`.
The main service, research datasets and `main` are not touched by the script; I tested only its insertion step on a copy of the config (one anchor, 15 lines added, inside the TLS server block) and the shell syntax; `nginx -t` itself needs root and was not run.

---
# Diagnosis 2026-12-28 evening: "Small-business modules are not enabled on this server yet"
* **Backend is fine:** the test API runs (`SMB_MODULES_ENABLED=1`), spec/datasets/connections/compute answer 200 with a valid token. Token `tester`: HS256, claim `userId`, about 150 h left. Verified locally: no token 401, valid 200, **expired 401**, wrong signature 401, garbage 401.
* **Cause:** the nginx route is **not installed yet**. `https://biap.dadashi.no/smb-test/global/smb/spec` answers an nginx HTML 404 with and without a token, and `/etc/nginx/sites-enabled/biap-dadashi` is unchanged (last modified 1 Sep). The installed APK (0.3.29) shows the "not enabled" text for *every* 404, so an nginx 404 looks like a switched-off feature.
* **Fix needed (root, one command):** `bash /home/ubuntu/wt-smb-nordic/deploy/staging-smb/enable-https-route.sh` (backup, `nginx -t`, reload only on success, then 401/401/200 checks). I cannot run it: no root.
* **App wording fixed in the source (not in the installed APK, no new build made):** a 404 without JSON now says "This address does not reach the BIAP server…" (`routeMissing`); only a JSON 404 means "modules off". Test added (mobile tests pass).
* **Compatibility with the installed APK:** it calls `<address>/global/smb/...` with `Authorization: Bearer <token>`, which is exactly what the route forwards (prefix `/smb-test/` is stripped); typed address: `https://biap.dadashi.no/smb-test`. No token change needed (not expired); to mint another: `python deploy/staging-smb/mint_token.py tester`.

---
# 0.3.30 (versionCode 33) — investigation after the route was installed
* **Public endpoint, tested from the VPS through the public name** (no phone log is readable: nginx logs are `www-data:adm`, I am not in `adm`): `/smb-test/global/smb/{spec,datasets,connections}` → no token 401, valid token 200; `//` double slash 200; `http://` redirects to https (and a client that drops the header gets 401); a **trailing slash** (`/spec/`) makes FastAPI redirect to a URL without `/smb-test` (404 on the main site). HTTP/1.1 and an `okhttp` User-Agent behave the same as curl.
* **The test API log shows no request from the phone** after the route was installed (only my own checks). So the phone's request never reached the API or never left the app in test mode. Candidates the logs cannot separate: (a) the request still received a 404 from the web server (address/scheme typed differently, e.g. a trailing path), (b) the app is not sending to the test server at all (production API answers a JSON 404 for the same text), (c) the text on screen was from an earlier attempt. The installed 0.3.29 shows the identical text for all of these.
* **What the app does (0.3.29 source):** `GET <address>/global/smb/spec`, headers `Authorization: Bearer <token>`, `Accept`/`Content-Type: application/json`, expects 200 JSON. Nothing in the paths or the parsing disagrees with the server (a copy of the same request returns 200).
* **0.3.30 makes the cause visible:** Test server now has **Check connection**: it prints the exact URL, the HTTP status, whether the answer is JSON, any redirect, and a one-line cause (token rejected / address leads to a web page, not the API / modules switched off / cannot reach). Every My Company error in a test build ends with `[HTTP n <url>]`. Tests added (107 pass, `tsc` clean).
* **Token replaced:** the old token is dead. I generated a new signing secret (mode 600), restarted only the test API and the test proxy, minted a new token (`~/biap-smb-staging/secrets/tester.token`, 7 days) and verified: new token 200 through the public HTTPS address, the new token is rejected by the old secret, the old token no longer verifies. No secret is in Git. Read the new token in Termius with `cat ~/biap-smb-staging/secrets/tester.token`; data of the `tester` customer is kept (same user id).
* **APK:** build `fb881c23-dc25-4c6b-a5d3-2bdf59bbbfef`, package `com.biap.global.smbtest`, same signing certificate as 0.3.29 (`f64f6891…25be`), so it updates 0.3.29 in place. Direct link: https://expo.dev/artifacts/eas/YM821gSJ0ktebuytbnjoyByNjMq1EPnZEopXD7-mn6w.apk . Copy for our own server (needs root): `install -m 644 /home/ubuntu/biap-smb-staging/downloads/BIAP-Global-Test-0.3.30-b7bc7def336d1253.apk /var/www/biap-global-web/download/` → `https://biap.dadashi.no/global/download/BIAP-Global-Test-0.3.30-b7bc7def336d1253.apk`.
