#!/bin/bash
cd /home/ubuntu/staging-validation-20261206
PY=/home/ubuntu/biap-global/BIAP/analysis/.venv-global/bin/python
for m in "NL EURONEXT_AMSTERDAM" "ES BME_MADRID" "NO EURONEXT_OSLO" "FI NASDAQ_HELSINKI" "IT EURONEXT_MILAN" "FR EURONEXT_PARIS" "SE NASDAQ_STOCKHOLM" "DE XETRA" "DE FRANKFURT" "GB LSE" "US NYSE" "US NASDAQ"; do
  set -- $m
  $PY valrun2.py $1 $2 >> driver2.log 2>&1
done
echo ALL_MARKETS_DONE >> driver2.log
