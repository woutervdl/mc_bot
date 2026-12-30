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
