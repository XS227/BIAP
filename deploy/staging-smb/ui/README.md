# UI flow test (real clicks and typing in headless Chrome)

Needs the test instance and the web proxy (`serve_web.py`, port 8302) running, and a Chrome binary.
`SHOT_DIR=<writable folder> node drive.mjs $PWD/flow.mjs` — drives the web build as the user whose token the proxy injects (it deletes and re-creates that user's KPI, Financial health and Unit economics data; use a throw-away user).
