---
name: backtesten
description: Voorspel al uitgekomen Metaculus-vragen alsof het de dag is waarop ze openden, en scoor de schatterrollen. Alleen op verzoek.
disable-model-invocation: true
---

# Backtesten

Doel: snel veel scores per schatterrol, zonder weken op uitkomsten te wachten.
Er wordt niets ingediend; alles gaat naar `notes/logboek/backtest.jsonl`.

## Vragen kiezen
`metac backtest --tournament fall-futureeval-2026 --limit 10` geeft uitgekomen vragen **zonder uitkomst**,
met `as_of`: de dag waarop de vraag opende. Neem alleen vragen die openden na de kennisgrens van het model
(standaard na 2026-07-01). Kies een mix van vraagtypes. Volgende batch: `--offset`.

## De regel: je bent op `as_of`
Alles wat na `as_of` gebeurde, bestaat niet. Concreet:
1. **Vraag lezen** zoals altijd met `metac show <id>`; noteer `as_of` bovenaan de vraaganalyse.
   Kijk niet naar de status, de uitkomst of de Metaculus-pagina van de vraag zelf.
2. **Nieuws** alleen met `metac news "<zoekopdracht>" --before <as_of> --days 30`. De CLI gooit artikelen van
   daarna weg.
3. **WebSearch** alleen voor het basiscijfer (historische gegevens), met `before:<as_of>` in de zoekopdracht.
   Open geen pagina die na `as_of` verscheen of is bijgewerkt.
4. **Geen marktprijzen**: die van nu weerspiegelen de uitkomst.
5. Hooguit vier zoekopdrachten per vraag. Een backtest draait om de rollen, niet om perfect onderzoek.

## Lekken
Zie je toch iets van na `as_of` dat de uitkomst verraadt (een kop, een samenvatting, een snippet, of je weet
het uit het gesprek), ga dan wel door maar zet `"leak": true` in de logregel en noem in één zin wat je zag.
Weet je de uitkomst al vóór de schatters starten, sla de vraag dan over.
`metac score` telt lekken standaard niet mee.

## Voorspellen en loggen
Voorspellen en kalibreren gaan precies zoals in een gewone run (drie rollen, zelfde invoer per rol).
Dien niets in en schrijf geen opmerking. Log per vraag:
```json
{"post_id": 46938, "type": "binary", "variant": "rollen-v1", "as_of": "2026-12-10", "leak": false,
 "estimates": {"buitenkant": 0.6, "binnenkant": 0.7, "tegenspraak": 0.55}, "final": 0.63}
```
met `metac log --file /tmp/bt-<id>.json --journal notes/logboek/backtest.jsonl`.

## Scoren
`metac score --journal notes/logboek/backtest.jsonl`. Schrijf de uitkomst per rol in de notitie van de
lopende fase. Trek pas conclusies over een rol bij 30 of meer vragen zonder lek.
