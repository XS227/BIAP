# Ressursgrenser for BIAP

| Hva | Minne | Swap | CPU |
|---|---|---|---|
| Alle BIAP-tjenester samlet (`biap.slice`) | 2,5 GB | 512 MB | 2 av 4 kjerner |
| `biap-fin` | 1,2 GB | 256 MB | felles |
| `biap-global` | 800 MB | 128 MB | felles |
| Tester og forskning (`biap-kjor`) | 1,5 GB | 256 MB | 1,5 kjerner |
| Bygging av appen (`biap-bygg`) | 3,6 GB | 1 GB | 2 kjerner, lavest prioritet |

Når en jobb når minnetaket, stoppes den. Andre prosjekter påvirkes ikke. Er under 20 GB ledig på disken, hopper de faste jobbene over kjøringen og skriver hvorfor i loggen. Prisene blir da ikke oppdatert før det er ryddet.

Installer: `sudo bash deploy/ressursgrenser/installer.sh`

Fjern igjen: `sudo bash deploy/ressursgrenser/installer.sh fjern`

Installasjonen starter `biap-fin`, `biap-global` og `biap-mcp` på nytt, bortsett fra når en prisjobb kjører.

## Bygge appen

Start alltid byggingen med `biap-bygg bash build.sh`. Da går nettsidene på serveren foran, og bare én bygging kjører om gangen. Neste bygging venter i kø i inntil 40 minutter.

Legg denne linjen rett under `#!/bin/bash` i byggeskriptet, så går det alltid gjennom grensene:

```bash
[ -n "${BIAP_BYGG:-}" ] || exec /usr/local/bin/biap-bygg bash "$(readlink -f "$0")" "$@"
```

Kotlin kjører i samme prosess som Gradle (`user/gradle.properties`). Det sparer omtrent 1 GB minne. Er taket for lavt, går byggingen nesten i stå. Øk da `MemoryHigh` og `MemoryMax` i `user/biapbygg.slice` litt.
