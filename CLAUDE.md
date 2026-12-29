# Regler for BIAP på den delte serveren

BIAP deler server med SIpress, SOMI, SETAEI og flere. BIAP skal aldri gjøre dem trege eller fylle disken. Grensene ligger i `deploy/ressursgrenser/`.

## Minne og CPU
- Kjør tester, forskning, bygg og testservere gjennom `biap-kjor`, for eksempel `biap-kjor python -m pytest analysis/tests`. Da gjelder et felles tak på 1,5 GB minne og 1,5 kjerner.
- Kjør én tung jobb om gangen, og aldri samtidig med prisjobbene (EU fra 17:00 UTC, USA fra 21:15 UTC).
- Stopp testservere du har startet, når du er ferdig.
- Nye systemd-tjenester skal ha `Slice=biap.slice`. Faste jobber skal også ha `ExecCondition=/usr/local/bin/biap-diskvakt`.
- Ikke hev et tak for å få en jobb gjennom. Del opp jobben, eller spør eieren.

## Disk
- `/tmp` ligger i minnet og havner i swap. Legg aldri data, arbeidskopier eller kopier av databaser der.
- Ta ikke full kopi av `/var/lib/biap-global` for en test. Bruk bare markedet du trenger, og slett kopien når testen er ferdig.
- Fjern arbeidskopien (`git worktree remove`) når grenen er merget. Legg ikke nye virtuelle miljøer i hver arbeidskopi.
- Er under 20 GB ledig, hopper BIAP-jobbene over kjøringen. Bruker BIAP mer enn 65 GB, stopper `biap-kjor` til det er ryddet. Se `/var/lib/biap-grenser/bruk.txt`.
- Slett aldri data uten å kontrollere at de finnes et annet sted, og spør eieren først.
