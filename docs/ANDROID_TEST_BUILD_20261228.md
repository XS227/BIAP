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
