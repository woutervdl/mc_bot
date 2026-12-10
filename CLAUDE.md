# mc_bot

Een bot die zelfstandig Metaculus-vragen voorspelt in de FutureEval-bottoernooien.
Doel: leren werken met agents, skills, MCP en Docker. Prijzengeld is bijzaak.

## Hoe een run verloopt
1. `metac budget` — stop direct als het budget voor deze run op is.
2. `metac open` — haal open vragen op die de bot nog niet heeft voorspeld.
3. Per vraag, in deze volgorde, met de bijbehorende skill:
   vraag-lezen → onderzoek → voorspellen (drie `schatter`-subagents) → kalibreren → indienen.
4. Schrijf per vraag een logregel in `notes/logboek/` (zie skill indienen).

## Vaste regels
- Verwerk hooguit het aantal vragen dat `metac budget` teruggeeft. Liever een vraag overslaan dan halverwege op de limiet stuiten.
- Dien alleen in via `metac submit`. Nooit direct de Metaculus-API aanroepen.
- Elke voorspelling krijgt een opmerking in het Engels die de echte redenering weergeeft. Zonder opmerking geen inzending.
- Binaire kansen blijven tussen 2% en 98%. De CLI dwingt dit af; probeer het niet te omzeilen.
- Verzin geen bronnen. Noem alleen pagina's die je echt hebt geopend.
- Tokens en wachtwoorden staan alleen in omgevingsvariabelen. Schrijf ze nooit in bestanden, logs of opmerkingen.

## Code
- Python 3.11+, pakket in `src/metac/`, tests met `pytest` in `tests/`.
- Draai `pytest` na elke codewijziging. Rode tests betekent: niet committen.
- Lessen uit missers horen in de skill waar ze bij passen, niet in dit bestand.
