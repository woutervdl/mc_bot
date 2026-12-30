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

## Run 19 december 2026
- Vier vragen uit het oefentoernooi (MiniBench had niets open): 43325 en 43322 als eerste live groepsinzendingen, plus 46224 en 47236. Alle vier ingediend met opmerking.
- **Verbruik schatters (gemeten):** 7.950–9.600 tokens per schatter-subagent (Sonnet), dus ~26.000 per vraag voor drie rollen. Een run van vier vragen kost zo ~105.000 Sonnet-tokens aan schatters. Het onderzoek en de kalibratie in de hoofdsessie (Opus) zijn groter, maar die kan ik van binnenuit niet meten.
- **Rate limit:** de opmerking op 43322 kreeg een Cloudflare-429 (fout 1015) vlak na de voorspelling. De client wachtte maar 2 en 4 s. Nu wacht hij bij een 429 30 s en daarna 60 s (of de `retry_after` uit het antwoord, maximaal 120 s).
- **Rollen:** bij 43322 lag de buitenkant (mediaan 3.75%) ver onder de andere twee (4.33% en 4.45%), omdat hij de marktrentes van ~4.8–5% niet kende. Dat is de bedoelde onafhankelijkheid, maar ook een zwakte: bij langzaam bewegende reeksen mist de buitenkant de huidige stand. Bij 47236 gaven alle drie 4%: het basiscijfer domineert en er was weinig nieuws.

## Dekking gemeten (19 december)
`metac coverage --days 7` voor MiniBench: 60 vragen geopend, allemaal met een venster van 3 uur, en de bot voorspelde er 0. Ze kwamen niet gelijkmatig: 31 op 14-12, 25 op 15-12, 4 op 16-12, daarna niets meer (tot 19-12 11:00 UTC). Het eerdere beeld van "4–8 per dag" klopt dus niet; MiniBench komt in golven. Een vaste run drie keer per week om 18:46 vangt zo'n golf alleen als hij toevallig op dat moment loopt.

Het seizoenstoernooi (`fall-futureeval-2026`) liep ook, maar zat niet in de run: CLAUDE.md keek alleen naar MiniBench en het oefentoernooi. Daar openden 5–19 december 53 vragen (1 tot 8 per dag, venster 3 uur, de laatste op 19-12 03:00 UTC); de bot voorspelde er 0. CLAUDE.md neemt het seizoenstoernooi nu mee. Onzeker: of het bot-account zonder aanmelding mag inzenden in dat toernooi; de eerste inzending laat het zien.

**Voorstel voor na 27 december:** in plaats van drie keer per week een volle run, elk uur een korte check (`metac open --closing-within 3`) die direct stopt als er niets open staat. Een lege check kost weinig; alleen bij een open vraag volgt de volle run. Dat besluit ligt bij Wouter, want het verbruik hangt af van hoeveel vragen er werkelijk vallen.

## Uurcheck zonder Claude (19 december, besluit Wouter)
Workflow `.github/workflows/bot-run.yml`:
- **Elk uur een check** in GitHub Actions met `metac watch`, zonder Claude. Die kijkt of er open vragen staan in MiniBench of het seizoenstoernooi waarop de bot nog niet voorspelde, en of het dagplafond (standaard 8 vragen) nog niet bereikt is. Een lege check kost niets van de Claude-limiet. Actions-minuten zijn gratis, want de repo is publiek.
- **Is er werk**, dan start `anthropics/claude-code-action@v1` met `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`). Dat token gebruikt het abonnement, geen API-tegoed. Claude doet hooguit 2 vragen per run volgens CLAUDE.md.
- **Het logboek** commit de workflow zelf naar main. Het dagplafond telt de logregels van vandaag, dus het werkt alleen als die regels op main staan.
- **Uit tot 27 december:** het schema draait pas als de variabele `BOTRUN_ENABLED` op `true` staat. Handmatig starten kan altijd (Actions > Bot-run > Run workflow).
- **Nog te controleren bij de eerste handmatige run:**
  - of `METACULUS_TOKEN` binnen de action bij Bash aankomt;
  - of push naar main is toegestaan.
- **Overbodig hierna:** de geplande taak "Metaculus-run" in de cloud (drie keer per week). Die kan uit blijven.

## Controle van de keten (30 december)
- **Uurschema:** GitHub voerde van 19 tot 30 december 42 geplande runs uit, met een mediaan van 6,5 uur ertussen. Van de 93 toernooivragen in die periode stond 35% open tijdens een start; met een start per uur was dat 100%. Daarom start `klok.yml` de Bot-run elk halfuur, via de wachttijd van een environment. Het schema van `bot-run.yml` blijft als reserve.
- **Plafond:** MiniBench opende op 28 en 29 december 60 vragen. Met 8 per dag haalt de bot daar hooguit 16 van, ook als de klok goed loopt (`BOTRUN_MAX_PER_DAY`).
- **Inzendingen:** alle tien nog zichtbare voorspellingen op Metaculus zijn gelijk aan het logboek. 43321, 43323 en 43327 geven nu een 404.
- **Onderzoek in de automatische runs:** er is geen tool geweigerd. Vier zoekopdrachten en geen geopend artikel over vier vragen was dus een keuze van het model (Sonnet 5.5).
- **Marktprijzen:** voor de meeste toernooivragen bestaat geen markt. Bij een steekproef van 25 vragen op Manifold en Polymarket had er één duidelijk dezelfde vraag (opkomst Servië).
