---
name: indienen
description: Dien een gekalibreerde voorspelling in op Metaculus met een opmerking, en log het resultaat. Laatste stap per vraag.
---

# Indienen

1. Schrijf een opmerking in het Engels van 80 tot 200 woorden:
   - de eindvoorspelling,
   - het basiscijfer en de twee of drie belangrijkste argumenten,
   - de bronnen die je echt hebt geopend.
   De opmerking moet de echte redenering weergeven; dat is een eis van het toernooi.
2. Dien in:
   ```
   metac submit <id> --binary 0.37 --comment-file /tmp/comment-<id>.md
   ```
   (of `--percentiles P5,P25,P50,P75,P95` / `--options`, zie `metac submit --help`).
   Bij datumvragen geef je de percentielen als datums: `--percentiles 2027-05-15,2027-09-30,...`.
   Negatieve percentielen mogen gewoon (`--percentiles -20,-8,-3,1,9`); de CLI vangt het minteken op.
   Gebruik voor numerieke vragen eerst `--preview` om de CDF te controleren.
   **Groepsvraag:** schrijf `/tmp/group-<id>.json` met een voorspelling per open deelvraag, met het label precies
   zoals in `metac show`: `{"2027": {"binary": 0.3}, "2028": {"percentiles": [1, 2, 3, 4, 5]}}`, en dien in met
   `metac submit <id> --group-file /tmp/group-<id>.json --comment-file ...`. Eén opmerking voor de hele groep.
3. Faalt de inzending, probeer het één keer opnieuw. Faalt hij weer, noteer de fout in het logboek en ga door met de volgende vraag.
4. Log de schattingen machineleesbaar, zodat we later elke rol apart kunnen scoren. Schrijf `/tmp/log-<id>.json`:
   ```json
   {"post_id": 43327, "type": "binary", "variant": "rollen-v1",
    "estimates": {"buitenkant": 0.03, "binnenkant": 0.02, "tegenspraak": 0.05},
    "final": 0.03}
   ```
   `type` zoals in `metac show`; waarden zoals bij `metac submit` (kans, vijf percentielen als lijst, datums als `"JJJJ-MM-DD"`, of `{"optie": kans}`). Draai daarna `metac log --file /tmp/log-<id>.json`. Bij een herinzending log je opnieuw; de laatste regel telt.
   Bij een groepsvraag log je één regel per deelvraag, met `"sub": "<label>"` en het type van de deelvraag.
5. Voeg een regel toe aan `notes/logboek/<jjjj-mm>.md`:
   ```
   | datum | vraag-id | titel | voorspelling | basiscijfer | schatters (a/b/c) | opmerking |
   ```
