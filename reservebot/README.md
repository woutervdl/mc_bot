# Reservebot

Toernooivragen (MiniBench en het seizoenstoernooi) staan maar ongeveer **drie uur** open,
op willekeurige tijden. De hoofdbot (Claude Code, een paar runs per week) mist er daardoor
veel. De reservebot draait elke twee uur via GitHub Actions en vult open vragen in die nog
geen voorspelling hebben.

## Hoe hij werkt

- Code: `src/metac/reserve.py`, commando `metac-reserve`.
- Per vraag één aanroep naar de Claude API met web search. De systeemprompt is de tekst van
  de skills vraag-lezen, onderzoek, vraagtypes en kalibreren, zodat beide bots dezelfde
  werkwijze volgen.
- Eén schatting per vraag (geen drie rollen), met een tegenargument vóór het eindgetal.
- Indienen gaat via dezelfde `MetaculusClient` als `metac submit`: dezelfde toernooivangrail,
  begrenzing op 2-98% en verplichte Engelse opmerking.
- Elke voorspelling komt in een JSONL-logboek met `variant: reservebot-v1`; in Actions is dat
  een artifact per run.
- Hooguit `--max` vragen per run (standaard 4) en nooit meer dan `metac budget`.

## Kosten

**Zonder `ANTHROPIC_API_KEY` doet hij een droge run**: vragen kiezen en prompts bouwen, maar
geen modelaanroep en geen inzending. Er wordt dan niets in rekening gebracht.

Met een sleutel betaal je per gebruik (Claude API, los van je Claude-abonnement). Zet in de
Claude Console een maandlimiet voordat je de sleutel toevoegt. Het model kies je met de
variabele `MC_RESERVE_MODEL` (standaard `claude-opus-5-5`; `claude-sonnet-5-5` kost de helft).

## Aanzetten

In GitHub: Settings > Secrets and variables > Actions.

| Soort | Naam | Waarde |
| --- | --- | --- |
| secret | `METACULUS_TOKEN` | token van het bot-account |
| secret | `ANTHROPIC_API_KEY` | optioneel; zonder sleutel alleen droge runs |
| variable | `MC_TOURNAMENTS` | bijvoorbeeld `minibench` |
| variable | `RESERVEBOT_ENABLED` | `true` om het schema van elke twee uur aan te zetten |

Met de hand starten kan altijd via Actions > Reservebot > Run workflow (standaard droog).

## Lokaal

```bash
docker build -f reservebot/Dockerfile -t mc_bot-reserve .
docker run --rm -e METACULUS_TOKEN mc_bot-reserve --dry-run
```
