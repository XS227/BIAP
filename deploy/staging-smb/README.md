# Test instance for the small-company modules (no production contact)

Runs this branch's Global API on `127.0.0.1:8301` with `SMB_MODULES_ENABLED=1`, its own data directory and its own secrets. It only READS the production data directory (copy in `setup.sh`).
Nothing here restarts, edits or depends on a production unit, timer or env file.

```
deploy/staging-smb/setup.sh        # once: copies reference data, creates the master key, signing secret and env file (all mode 600, outside the repo)
deploy/staging-smb/start.sh        # starts uvicorn (loopback only) and writes a pid file
python deploy/staging-smb/mint_token.py tester   # writes ~/biap-smb-staging/secrets/tester.token (7 days); another name = another customer
deploy/staging-smb/stop.sh         # stops only the pid it started
```
Variables: `STAGING_ROOT` (default `~/biap-smb-staging`), `STAGING_PORT` (default 8301), `STAGING_VENV_BIN` (default: the Global virtualenv's `bin`, used read-only), `STAGING_PYTHON` for setup/mint.
Reach it from your computer with an SSH tunnel: `ssh -L 8301:127.0.0.1:8301 <server>`; send `Authorization: Bearer <contents of tester.token>`.
The server refuses every call without a valid token because `BIAP_AUTH_JWT_SECRET` is set by `start.sh` (without it any string would be accepted as a login).

## Module matrix (`matrix/`)
`matrix/run-matrix.mjs` runs every listed-company module for a list of companies against the test instance and writes `matrix.json`:
Fundamental/decision (analyze), the six agent signals, Risk Agent, Performance Agent, Decision Accuracy, Audit Analysis and all 23 business modules (the app's own TypeScript, run unchanged through `matrix/alias-loader.mjs`), Kiasha tiers and scan per market, and the Portfolio Agent. The AI company analysis is deliberately not run (it calls an external AI service).
```
STAGING_TOKEN=$(cat ~/biap-smb-staging/secrets/tester.token) STAGING_URL=http://127.0.0.1:8301 EXPO_PUBLIC_BIAP_GLOBAL_API_BASE=http://127.0.0.1:8301 \
MOBILE_SRC=$PWD/mobile-global/src node --experimental-strip-types --no-warnings --import $PWD/deploy/staging-smb/matrix/register.mjs \
  deploy/staging-smb/matrix/run-matrix.mjs <out-dir> deploy/staging-smb/matrix/companies-eu13.json
```
