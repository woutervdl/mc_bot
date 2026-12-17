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
3. Faalt de inzending, probeer het één keer opnieuw. Faalt hij weer, noteer de fout in het logboek en ga door met de volgende vraag.
4. Voeg een regel toe aan `notes/logboek/<jjjj-mm>.md`:
   ```
   | datum | vraag-id | titel | voorspelling | basiscijfer | schatters (a/b/c) | opmerking |
   ```
