---
name: vraag-lezen
description: Lees een Metaculus-vraag grondig voordat je onderzoek doet. Gebruik dit als eerste stap bij elke nieuwe vraag.
---

# Vraag lezen

1. Haal de vraag op met `metac show <id>`. Staat er `hidden_fields` in de uitvoer, dan verbergt Metaculus de vraagtekst of de resolutiecriteria (dat gebeurt bij uitgekomen vragen). Sla de vraag dan over: zonder criteria kun je niet voorspellen.
2. Schrijf in maximaal tien regels op:
   - **Type:** binair, numeriek, discreet, datum, meerkeuze of groep. Bij een groep: het type van de deelvragen en de labels van de open deelvragen.
   - **Wat telt als JA** (of welke waarde telt), letterlijk volgens de resolutiecriteria.
   - **Resolutiebron:** welke instantie of pagina beslist.
   - **Deadline:** wanneer de vraag sluit en wanneer hij uitkomt.
   - **Grenzen** bij numerieke vragen: onder- en bovengrens, en of die open zijn.
   - **Valkuilen:** kleine lettertjes, uitzonderingen, tijdzones.
   - **Twijfel over de resolutie:** een geval waarvan niet duidelijk is of het meetelt. Noteer het; onderzoek kijkt dan in `metac comments <id>`.
   - **Aantal voorspellers:** gaat de vraag over deelname aan de vraag zelf, gebruik dan `forecasters` uit `metac show`; de Metaculus-pagina is niet te openen (403).
3. Vraagt de vraag iets wat alleen kan gebeuren door een gebeurtenis die nog niet bekend is, noteer dan de *status quo*: wat gebeurt er als er niets verandert?

Het resultaat van deze stap gaat letterlijk mee naar onderzoek en naar elke schatter.
