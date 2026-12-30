---
name: backtesten
description: Voorspel al uitgekomen vragen (Polymarket) alsof het de dag is waarop ze openden, en scoor de schatterrollen. Alleen op verzoek.
disable-model-invocation: true
---

# Backtesten

Doel: snel veel scores per schatterrol, zonder weken op uitkomsten te wachten.
Er wordt niets ingediend; alles gaat naar `notes/logboek/backtest.jsonl`.

## Vragen kiezen
`metac backtest --source polymarket --limit 10` geeft uitgekomen ja/nee-vragen **zonder uitkomst en zonder prijs**,
met `as_of`: drie dagen na de opening, omdat de prijs van een nieuwe markt eerst niets zegt. Vragen die al in `backtest.jsonl` staan, slaat hij over. Metaculus
(`--source metaculus`) werkt niet voor bots: die krijgen criteria en uitkomst van uitgekomen vragen niet te zien.

**Kennisgrens:** neem alleen vragen die openden na de kennisgrens van elk model dat meedoet, dus van de schatters
én van de hoofdsessie. Volgens de modellenpagina van Anthropic is dat voor Opus 5.6 en Sonnet 5.6 oktober 2026;
daarom staat `--after` standaard op 2026-11-01. Controleer dit bij elk nieuw model en geef anders `--after` mee.

## De regel: je bent op `as_of`
Alles wat na `as_of` gebeurde, bestaat niet. Concreet:
1. **Vraag lezen** uit de uitvoer van `metac backtest` (titel, criteria, geplande einddatum); noteer `as_of`
   bovenaan de vraaganalyse. Open de marktpagina of de markt-API niet.
   Verraadt een later toegevoegde toelichting in de criteria de uitkomst, behandel dat dan als een lek.
2. **Nieuws** alleen met `metac news "<zoekopdracht>" --before <as_of> --days 30`. De CLI gooit artikelen van
   daarna weg.
3. **Geen WebSearch.** `before:<as_of>` werkt daar niet: in de proef (30-12-2026) verraadden titels van latere
   pagina's de uitkomst bij drie vragen. Haal het basiscijfer uit eigen kennis en zeg dat erbij. Open met WebFetch
   alleen een artikel waarvan de datum aantoonbaar vóór `as_of` ligt.
4. **Geen marktprijzen**: die van nu weerspiegelen de uitkomst.
5. **Eén vraag per sessie** waar dat kan, anders op volgorde van `as_of`. Nieuws bij een latere vraag verraadt
   soms de uitkomst van een eerdere.
6. Hooguit vier zoekopdrachten per vraag. Een backtest draait om de rollen, niet om perfect onderzoek.

## Lekken
Ook `metac news` is niet waterdicht: een site kan een pagina bijwerken en de oude datum houden.
Zie je toch iets van na `as_of` dat de uitkomst verraadt (een kop, een samenvatting, een snippet, of je weet
het uit het gesprek), ga dan wel door maar zet `"leak": true` in de logregel en noem in één zin wat je zag.
Weet je de uitkomst al vóór de schatters starten, sla de vraag dan over.
`metac score` telt lekken standaard niet mee.

## Voorspellen en loggen
Voorspellen en kalibreren gaan precies zoals in een gewone run (drie rollen, zelfde invoer per rol).
Dien niets in en schrijf geen opmerking. Log per vraag:
```json
{"post_id": 512345, "source": "polymarket", "type": "binary", "variant": "rollen-v1", "as_of": "2026-12-10", "leak": false,
 "estimates": {"buitenkant": 0.6, "binnenkant": 0.7, "tegenspraak": 0.55}, "final": 0.63}
```
met `metac log --file /tmp/bt-<id>.json --journal notes/logboek/backtest.jsonl`.

## Scoren
`metac score --journal notes/logboek/backtest.jsonl`. Draai dit pas als alle
vragen van de ronde gelogd zijn, want het toont de uitkomsten. `markt` is de marktprijs vlak vóór `as_of`;
`versus_market` geeft het verschil met de eindvoorspelling en de standaardfout. Vergelijk varianten met
`--variant <naam>` op dezelfde vragen. Schrijf de uitkomst per rol in de notitie van de
lopende fase. Trek pas conclusies over een rol bij 30 of meer vragen zonder lek.
