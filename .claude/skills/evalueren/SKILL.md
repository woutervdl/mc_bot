---
name: evalueren
description: Maak het wekelijkse rapport over scores, kosten en missers van de bot, en verwerk lessen in de skills. Gebruik eens per week of op verzoek.
disable-model-invocation: true
---

# Evalueren

1. Haal uitgekomen vragen en de officiële scores op met `metac results --since <datum>`. Kijk met `metac coverage --days 7` hoeveel MiniBench-vragen de runs misten.
   Scoor daarnaast elke schatterrol apart met `metac score`. Die scores zijn eigen log-scores (0 = gokken, hoger is beter), bedoeld om de rollen onderling te vergelijken.
2. Schrijf `notes/weekrapporten/<jjjj>-W<week>.md` met:
   - aantal voorspelde en gemiste vragen,
   - gemiddelde score, en vergelijking met de vorige week,
   - per rol (buitenkant, binnenkant, tegenspraak) en voor de eindvoorspelling: gemiddelde score en hoe vaak die rol de beste was,
   - de drie grootste missers met per misser één zin: lag het aan de vraag lezen, het onderzoek, de schatters of de kalibratie?
3. Leidt een misser tot een les die vaker zal gelden, voeg die dan toe aan de skill waar hij hoort. Kort en concreet, één regel per les.
4. Verander nooit meer dan één skill per week. Anders weet je niet wat het effect veroorzaakte.
