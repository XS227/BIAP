#!/bin/bash
cd /home/ubuntu/staging-validation-20261206
PY=/home/ubuntu/biap-global/BIAP/analysis/.venv-global/bin/python
for m in "FR EURONEXT_PARIS" "IT EURONEXT_MILAN" "ES BME_MADRID" "NO EURONEXT_OSLO" "NL EURONEXT_AMSTERDAM" "GB LSE" "SE NASDAQ_STOCKHOLM" "US NYSE"; do
  set -- $m
  $PY valrun3.py $1 $2 >> driver3.log 2>&1
done
echo ALL_DONE >> driver3.log
