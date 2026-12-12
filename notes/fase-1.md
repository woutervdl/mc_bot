# Fase 1: fundament zonder taalmodel

Afgerond op 12 december 2026. Doel van de fase: alles wat de bot nodig heeft om
met Metaculus te praten, zonder dat er al een taalmodel aan te pas komt.
Leerdoelen: REST, MCP, Docker en testen in CI.

## Wat er staat

- **API-client** (`src/metac/client.py`): vragen ophalen, open vragen filteren
  op toernooi en eigen voorspellingen, voorspelling plus privé-opmerking indienen.
- **CDF-opbouw** (`src/metac/forecast.py`): van vijf percentielen naar een geldige
  201-punts-CDF voor numerieke, discrete en datumvragen, binnen de stapgrenzen van Metaculus.
- **Validatie** (`src/metac/validation.py`): binaire kansen tussen 2% en 98%,
  meerkeuzekansen die optellen tot 1, opties precies zoals op de vraag.
- **CLI `metac`**: `whoami`, `budget`, `open`, `show`, `submit` met `--dry-run` en `--preview`.
- **MCP-server `metac-mcp`**: dezelfde functies als tools, met dezelfde client en regels.
- **Hook** (`.claude/hooks/guard.py`): blokkeert directe API-aanroepen, tonen van
  het token en `metac submit` zonder opmerking.
- **Tests**: 54 pytest-tests, zonder netwerk (de API wordt nagebootst).
- **Docker**: `Dockerfile` en `.devcontainer/` voor een ontwikkelomgeving waarin
  tests en CLI draaien, als niet-rootgebruiker en zonder `.env` in het image.
- **CI** (`.github/workflows/ci.yml`): tests direct op Python 3.12, dezelfde tests
  in de Docker-image, en gitleaks over de werkmap en de hele git-geschiedenis.

## Keuzes

- **Eigen CLI als enige weg naar Metaculus.** De agent roept nooit zelf de API aan;
  zo zitten validatie en vangrails op één plek en zijn ze te testen.
- **Vangrail op toernooi.** `metac submit` weigert elke vraag buiten
  `MC_TOURNAMENTS`. Standaard is dat alleen `bot-testing-area`, zodat een fout in
  een skill nooit in een echt toernooi belandt.
- **Token als network secret** in de cloudomgeving: de proxy zet de header, het token
  staat in geen enkel bestand. Lokaal komt het uit `.env`, dat in `.gitignore` en
  `.dockerignore` staat.
- **Geen afhankelijkheden voor de kern.** De client gebruikt alleen de standaardbibliotheek;
  alleen de MCP-server heeft het `mcp`-pakket nodig.
- **gitleaks met vaste versie** (v8.30.1), zodat een nieuwe release de CI niet onverwacht verandert.

## Bekende beperkingen

- **Groepsvragen, conditionele vragen en notebooks worden overgeslagen** door `metac open`
  en `metac show`. In de toernooien komen groepsvragen geregeld voor; dat is een gat
  dat we in een latere fase moeten dichten.
- **`MC_TOURNAMENTS` moet nog gezet worden** voor MiniBench of het seizoenstoernooi.
  Tot die tijd kan de bot alleen in het oefentoernooi indienen.
- **AskNews is vanuit de cloud niet bereikbaar.** `api.asknews.app` en
  `auth.asknews.app` worden door het netwerkbeleid van de cloudomgeving geweigerd
  (HTTP 403 op de proxy). Die hosts moeten bij de toegestane domeinen, en er moet nog
  AskNews-toegang worden aangevraagd. Metaculus zelf is wel bereikbaar.
- **De hook is een vangnet, geen slot.** Hij herkent letterlijke patronen in
  Bash-commando's; een Python-script dat zelf de API aanroept, glipt erlangs.
  De echte bescherming is de toernooivangrail in de client.
- **Docker in de cloudsessie** heeft proxy en CA-certificaat nodig om te bouwen
  (`--network host` en de proxy als build-arg). De Dockerfile zelf blijft daar
  bewust vrij van; op GitHub Actions en lokaal is het niet nodig.
- **Indienen is live alleen met `--preview` getest.** Een echte inzending op het
  oefentoernooi is de eerste stap van fase 2.
- **De devcontainer laadt `.env` niet vanzelf**, zodat hij ook zonder dat bestand start.
  Voor live CLI-aanroepen in de container: `docker run --env-file .env ...`.

## Volgende fase

Fase 2: het taalmodel erbij, met de skills vraag-lezen tot en met indienen,
eerst op het oefentoernooi.
