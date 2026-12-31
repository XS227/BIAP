#!/bin/bash
# Installerer grensene for BIAP. Bruk: sudo bash installer.sh        Fjern igjen: sudo bash installer.sh fjern
set -eu
[ "$(id -u)" = 0 ] || { echo "Kjør med sudo"; exit 1; }
cd "$(dirname "$(readlink -f "$0")")"
S=${BIAP_SYSTEMD:-/etc/systemd/system}; B=${BIAP_BIN:-/usr/local/bin}; U=${BIAP_BRUKER:-/home/ubuntu/.config/systemd/user}
FASTE="biap-fin biap-global biap-mcp"
JOBBER="biap-global-price-refresh-eu biap-global-price-refresh-us biap-global-universe-refresh biap-global-de-benchmark biap-global-fx-refresh biap-listed-company-baseline biap-market-memory biap-weekly-market-report biap-performance-evaluator biap-paper-equity-snapshot kiasha-performance-evaluator biap-kiasha-auto-invest"
N=60-biap-grenser.conf
reload(){ [ -n "${BIAP_PROVE:-}" ] && return 0; systemctl daemon-reload; sudo -u ubuntu XDG_RUNTIME_DIR=/run/user/1000 systemctl --user daemon-reload; }
if [ "${1:-}" = fjern ]; then
  [ -n "${BIAP_PROVE:-}" ] || systemctl disable --now biap-diskmaal.timer || true
  for u in $FASTE $JOBBER; do rm -f "$S/$u.service.d/$N"; done
  rm -f "$S/biap.slice" "$S"/biap-diskmaal.{service,timer} "$U/biapforskning.slice" "$U/biapbygg.slice" "$U/biap-sustainability-worker.service.d/$N" "$B"/biap-{diskvakt,kjor,diskmaal,bygg}
  reload; echo "Fjernet. Start biap-fin, biap-global og biap-mcp på nytt når det passer."; exit 0
fi
install -m755 bin/biap-diskvakt bin/biap-kjor bin/biap-diskmaal bin/biap-bygg "$B/"
install -m644 system/biap.slice system/biap-diskmaal.service system/biap-diskmaal.timer "$S/"
for u in $FASTE $JOBBER; do
  [ -f "$S/$u.service" ] || [ -n "${BIAP_PROVE:-}" ] || { echo "hopper over $u (finnes ikke)"; continue; }
  f=system/jobb.conf; case $u in biap-mcp) f=system/tjeneste.conf;; biap-fin|biap-global) f=system/$u.conf;; esac
  install -d "$S/$u.service.d"; install -m644 $f "$S/$u.service.d/$N"
done
install -d -o ubuntu -g ubuntu "$U/biap-sustainability-worker.service.d"
install -o ubuntu -g ubuntu -m644 user/biapforskning.slice user/biapbygg.slice "$U/"
install -o ubuntu -g ubuntu -m644 user/jobb.conf "$U/biap-sustainability-worker.service.d/$N"
# Kotlin i samme prosess som Gradle sparer ca. 1 GB. Andre valg i filen beholdes.
G=${BIAP_GRADLE:-/home/ubuntu/.gradle}; install -d -o ubuntu -g ubuntu "$G"
grep -qs '^kotlin.compiler.execution.strategy=' "$G/gradle.properties" || cat user/gradle.properties >> "$G/gradle.properties"
chown ubuntu:ubuntu "$G/gradle.properties"
reload
[ -n "${BIAP_PROVE:-}" ] && { echo "prøve ferdig"; exit 0; }
systemctl enable --now biap-diskmaal.timer
if systemctl list-units --state=activating --no-legend 'biap-global-price-refresh-*' | grep -q .; then
  echo "En prisjobb kjører nå, så tjenestene startes ikke på nytt. Kjør senere: sudo systemctl restart $FASTE"
else
  for u in $FASTE; do systemctl restart $u; done; sleep 8
  for u in $FASTE; do echo "$u: $(systemctl is-active $u), gruppe $(systemctl show $u -p Slice --value)"; done
fi
echo "Ferdig."
