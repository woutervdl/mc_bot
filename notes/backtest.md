# Backtest op Polymarket

Metaculus verbergt uitkomsten voor bots, dus we toetsen op uitgekomen Polymarket-vragen
(`metac backtest --source polymarket`, skill backtesten, workflow `backtest.yml`).

## Proef, 30 december 2026: 10 vragen, drie Sonnet-schatters, mediaan
| | Baseline-score | Brier |
| --- | --- | --- |
| eindvoorspelling (mediaan) | 29,8 | 0,175 |
| buitenkant | 3,0 | |
| binnenkant | 34,1 | |
| tegenspraak | 10,9 | |

Tien vragen zeggen niets over welke rol beter is. De grootste missers: Cat in the Hat (18% gegeven, uitkomst ja),
HOOD naar 70 dollar (23%, ja) en Vail (64%, nee).

**Geen geldige marktvergelijking.** De marktprijs een dag na opening is vaak nog een lege beginprijs: Lutnick ging
van 72% naar 29% in een etmaal, de Saoedische pijpleiding van 50,5% naar 27%. Tegen die prijs "won" de bot (Brier 0,205 voor
de markt), maar een etmaal later stond de markt op 0,148 en dus beter dan de bot. Die latere prijs bevat wel een dag extra
nieuws. Sindsdien ligt de peildatum drie dagen na de opening en geeft `metac score` voor deze tien geen marktprijs.

**Verbruik:** 324.000 tokens voor 30 schatters, dus ruim 32.000 per vraag. Het onderzoek in de hoofdsessie is niet gemeten.

**Lekken:** WebSearch negeert `before:`. Bij zeven van de eerst gekozen vragen verraadde onderzoek (deels) de uitkomst;
die zijn vóór het schatten vervangen. Daarom krijgt elke vraag in de workflow een eigen sessie zonder webtoegang.
De selectie van de proef is dus niet helemaal willekeurig.

## Ronde 1, 30 december 2026: Opus 5.5 tegen Sonnet 5.5 als schatter
Runs 52777347081 en 52779917296. 30 vragen, dun onderzoek (alleen koppen), zelfde dossier voor beide sets schatters.
3 vielen af door een lek, 1 door een logboek in de verkeerde map. Bij 10 van de 26 overgebleven vragen was de uitkomst ja.

| | Baseline-score | Brier (lager is beter) |
| --- | --- | --- |
| Marktprijs op de peildatum | 4,6 | 0,233 |
| Altijd 50% | 0,0 | 0,250 |
| Sonnet, mediaan | -23,7 | 0,280 |
| Opus, mediaan | -21,1 | 0,284 |
| Sonnet, buitenkant / binnenkant / tegenspraak | -35,3 / -21,1 / -26,8 | 0,302 / 0,274 / 0,285 |
| Opus, buitenkant / binnenkant / tegenspraak | -34,5 / -22,3 / -18,5 | 0,306 / 0,290 / 0,280 |
| Sonnet, mediaan 30% richting 50% (logit x 0,7) | -9,6 | 0,264 |
| Opus, mediaan 30% richting 50% (logit x 0,7) | -7,9 | 0,264 |

- **Opus min Sonnet:** 2,6 punten, standaardfout 6,2. Geen aantoonbaar verschil.
- **Bot min markt:** Sonnet -28 (standaardfout 20), Opus -26 (standaardfout 17). De markt lijkt beter, maar zeker is het niet.
- **Minder extreem** scoorde 13 à 14 punten beter (standaardfout ongeveer 8), maar dat is achteraf op dezelfde vragen berekend.
  Factor 0,7 staat hierbij vast als hypothese voor de volgende ronde; niet opnieuw afstellen op deze vragen.
- Een paar missers bepalen veel: Puerto Rico wint Miss Universe (3% gegeven) en Netanyahu weg (5%).
- De selectie laat vragen weg die de markt al bijna zeker wist. Scores zijn dus lager dan op een gewone mix en niet te
  vergelijken met een Metaculus-klassement.
- **Verbruik:** 25 vragen kostten omgerekend $10,42 aan API-prijs, waarvan $2,55 voor de Opus-schatters.
- Sonnet 5.6 en Opus 5.6 werken in Actions op het abonnement (proefrun 52783337934, één vraag, $0,49).

## Opzet ronde 2 (vastgelegd vóór de start)
- **Probleem in ronde 1:** alleen vragen met een marktprijs tussen 5% en 95%. Op twijfelgevallen wint "dichter bij 50%"
  bijna vanzelf, dus een deel van de 13 à 14 punten komt mogelijk door de selectie.
- **Steekproef:** marktprijs van 2% tot 98%, verder dezelfde filters en volgorde. Alleen nieuwe vragen.
- **Hypothese:** logit x 0,7 op de mediaan scoort beter dan de mediaan zelf. De factor staat vast in `journal.TEMPER`.
- **Rapportage:** `metac score` geeft alle vragen samen, twijfelgevallen (marktprijs 10-90%) en de rest apart.
- **Beslisregel:** alleen invoeren als het verschil over alle vragen samen positief is en groter dan twee standaardfouten.
- **Aanwijzing uit ronde 1:** temperen hielp bij 23 twijfelgevallen (17 à 18 punten) en kostte ruim 13 punten bij de 3 andere vragen.
- **Voorraad:** 92 nieuwe vragen, waarvan 69 twijfelgevallen en 23 andere.
