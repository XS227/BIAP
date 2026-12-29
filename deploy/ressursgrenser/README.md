# Ressursgrenser for BIAP

| Hva | Minne | Swap | CPU |
|---|---|---|---|
| Alle BIAP-tjenester samlet (`biap.slice`) | 2,5 GB | 512 MB | 2 av 4 kjerner |
| `biap-fin` | 1,2 GB | 256 MB | felles |
| `biap-global` | 800 MB | 128 MB | felles |
| Tester og forskning (`biap-kjor`) | 1,5 GB | 256 MB | 1,5 kjerner |

Når en jobb når minnetaket, stoppes den. Andre prosjekter påvirkes ikke. Er under 20 GB ledig på disken, hopper de faste jobbene over kjøringen og skriver hvorfor i loggen. Prisene blir da ikke oppdatert før det er ryddet.

Installer: `sudo bash deploy/ressursgrenser/installer.sh`

Fjern igjen: `sudo bash deploy/ressursgrenser/installer.sh fjern`

Installasjonen starter `biap-fin`, `biap-global` og `biap-mcp` på nytt, bortsett fra når en prisjobb kjører.
