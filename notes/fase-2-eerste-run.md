# Fase 2: eerste volledige run

17 december 2026, oefentoernooi (`bot-testing-area`), account `abot_v0`.
Budget 4 vragen; van de 7 open vragen de eerste 4 genomen, wat toevallig alle
vier de vraagtypes behalve meerkeuze dekt.

## Ingediend

| Vraag | Type | Voorspelling |
| --- | --- | --- |
| 43323 Trump net approval op 31-12 | numeriek | mediaan -23,8 (nu -23,3) |
| 43327 EU-vertrek van een van de zes oprichters | binair | 2% |
| 43321 Vertrek van 15 topfunctionarissen VS | discreet | 4: 31%, 5: 41%, 6: 17% |
| 43324 Opheffen staat van beleg Oekraïne | datum | ca. 6% voor 28-05-2027 |

Alle vier met opmerking, via `metac submit`. 43321 is één keer opnieuw
ingediend nadat de CDF-opbouw was verbeterd (zelfde percentielen).
Regels per vraag staan in `logboek/2026-12.md`.

## Fouten gevonden en gerepareerd

1. **CDF-opbouw zette kans op onmogelijke uitkomsten.** Bij een open grens kwam
   altijd 2,5% voorbij de grens, ook als de verdeling ver weg lag (Trump-vraag:
   5% kans op een waarde onder -35 of boven 0). Bij een gesloten grens liep de
   staart lineair door tot de grens (datumvraag: kans op datums in 2022-2026;
   discrete vraag: kans op 0 tot 3 vertrekken terwijl er al 4 vaststaan).
   Nu loopt de staart vanaf P5/P95 door met de halve helling van het buitenste
   segment en raakt hij nul als de grens ver weg ligt.
2. **`metac open` toonde vragen die al voorspeld waren.** De lijst van `/posts/`
   bevat geen eigen voorspellingen, dus het filter deed niets. Nu filtert
   Metaculus zelf met `not_forecaster_id`. Een eerste poging (details per vraag
   ophalen) liep na 7 verzoeken tegen de rate limit van Cloudflare aan.
3. **Datumvragen vroegen unix-seconden.** `--percentiles` accepteert nu ook
   datums (JJJJ-MM-DD).

## Lessen in de skills

- `voorspellen/vraagtypes.md`: percentielen strikt oplopend, bij discrete
  vragen tussenwaarden gebruiken; datums als JJJJ-MM-DD.
- `indienen`: datums als percentielen.

## Wat opviel

- **De schatters zijn weinig onafhankelijk.** Ze krijgen hetzelfde dossier en
  hetzelfde model (Sonnet) en komen bijna op dezelfde getallen uit. De
  spreiding tussen de drie zegt daardoor weinig over de echte onzekerheid.
  Opties: verschillende modellen, of één schatter met alleen het basiscijfer.
- **Het dossier stuurt.** "Every pollster shows a record low" in het dossier
  liet alle drie de schatters de mediaan op precies dezelfde manier verschuiven.
- **Twijfel over resolutie hoort in de vraaganalyse.** Bij 43321 hangt een
  hele eenheid af van of Stephen Miller meetelt. Die vraag hoort eigenlijk in
  de Metaculus-opmerkingen te worden nagezocht; de CLI kan die nog niet lezen.
- **Een run kost limiet:** 4 vragen, 13 schatters, ongeveer 20 zoekopdrachten.
- **Rate limit van Metaculus** zit bij ongeveer 10 snelle verzoeken; de client
  probeert opnieuw bij 429, maar een reeks detailverzoeken haalt dat niet.

## Bekende beperkingen

- `not_forecaster_id` laat waarschijnlijk ook vragen weg met een ingetrokken
  voorspelling. Dat komt zelden voor; `metac open --all` toont ze wel.
- Het minimale "vloertje" van Metaculus (1% verdeeld over het bereik) blijft
  kans op onmogelijke waarden zetten; dat is een eis van de API.
