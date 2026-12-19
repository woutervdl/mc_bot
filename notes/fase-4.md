# Fase 4: dekking en vangnet

## Belangrijkste ontdekking (19 december 2026)

Vragen in MiniBench en het seizoenstoernooi staan maar **3 uur** open, op willekeurige
tijden over de hele dag (gecontroleerd op de laatste 20 MiniBench-vragen en 100 vragen
uit het herfsttoernooi; elke vraag precies 3 uur). Per dag openen er zo'n 4 tot 8.
De geplande hoofdbot (ma/wo/vr 18:46) vangt daar maar een paar van.

## Reservebot (gebouwd)

`metac-reserve`, Docker-image in `reservebot/`, workflow `.github/workflows/reservebot.yml`
(elke twee uur, alleen als `RESERVEBOT_ENABLED=true`). Eén Claude API-aanroep per vraag met
web search en de skills als prompt. Zonder `ANTHROPIC_API_KEY` alleen droge runs, dus geen
kosten. Zie `reservebot/README.md`.

Droog getest tegen Metaculus (oefentoernooi: 7 open vragen gevonden, prompts van 9-12k
tekens). Nog niet echt gedraaid: daarvoor zijn een API-sleutel en een besluit over de
kosten nodig.

## Groepsvragen (gebouwd in fase 3)

Zie `notes/fase-3.md`.

## Open

- Besluit (19 december): lage dekking accepteren. Geen API-kosten; de hoofdbot draait vanaf 28 december
  drie keer per week. Na de eerste runs bekijken we het echte verbruik; daarna kan Wouter kiezen voor
  vaker draaien (bijvoorbeeld dagelijks). De reservebot blijft klaarstaan zonder sleutel, voor als er
  ooit gratis tegoed van Metaculus komt.
- Secrets in GitHub (`METACULUS_TOKEN`, eventueel `ANTHROPIC_API_KEY`) moet Wouter zelf zetten.
- Het logboek van de reservebot staat per run als artifact in Actions, niet in de repo.
