#!/bin/bash
# Offline staging server on 127.0.0.1:8197 over the copied data (no outbound network). Flags copied by name from production, values never printed.
set -a
for n in BIAP_GLOBAL_ONLINE_FIRST DECISION_MODE BIAP_INVESTMENT_SCOPE DECISION_LOGIC_VERSION DECISION_ACCURACY_AGENT_ENABLED RISK_AGENT_ENABLED PERFORMANCE_AGENT_ENABLED BIAP_GLOBAL_RANKING_MARKETS BIAP_GLOBAL_LIVE_TRADING_ENABLED; do
  v=$(grep -E "^$n=" /home/ubuntu/biap-global/BIAP/analysis/.env.global | head -1 | cut -d= -f2-); [ -n "$v" ] && export $n="$v"
done
export BIAP_GLOBAL_DATA_DIR=/home/ubuntu/staging-validation-20261206/data BIAP_SEC_USER_AGENT="BIAP-staging-validation" PYTHONPATH=/home/ubuntu/wt-stage2/analysis
cd /home/ubuntu/wt-stage2/analysis
exec /home/ubuntu/biap-global/BIAP/analysis/.venv-global/bin/python ../tools/staging_offline_server.py --port 8197
