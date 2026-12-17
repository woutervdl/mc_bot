# Fase 3: meten en schatters die echt verschillen

17 december 2026. Het oorspronkelijke plan voor fase 3 (skills onderzoek en
kalibreren, drie schatters) was in fase 2 al gebouwd. Fase 3 pakt daarom de
belangrijkste les uit fase 2 aan: drie schatters met hetzelfde dossier en
hetzelfde model zijn nauwelijks onafhankelijk, en zonder meting weten we niet
of een verandering helpt.

## Wat er staat

- **`metac results`**: uitgekomen vragen waarop de bot voorspelde, met uitkomst
  en de officiële scores (`score_data` uit Metaculus). Per vraag is een
  detailverzoek nodig; de client wacht 1,5 s ertussen vanwege de rate limit.
- **`metac log` en `notes/logboek/voorspellingen.jsonl`**: per voorspelling alle
  schattingen apart, plus de eindvoorspelling en een `variant`-label.
- **`metac score`**: eigen log-score (0 = gokken, hoger is beter) per schatterrol
  op uitgekomen vragen. Omdat alle rollen op dezelfde vraag scoren, is dit een
  gepaarde vergelijking.
- **`metac comments <id>`**: opmerkingen van Metaculus-medewerkers. Bots mogen
  alleen die (en hun eigen) opmerkingen lezen; daar staan juist de
  verduidelijkingen over randgevallen.
- **Drie rollen in plaats van drie kopieën** (`schatter.md`, skill voorspellen):
  `buitenkant` krijgt alleen basiscijfer en vraaganalyse, geen nieuws;
  `binnenkant` het volledige dossier; `tegenspraak` het volledige dossier maar
  moet eerst het sterkste argument voor de andere uitkomst uitwerken.
  Alle drie op Sonnet, zodat er één ding tegelijk verandert.
- **Dossier in twee secties** (skill onderzoek), en feiten in plaats van
  kwalificaties ("laagste waarde dit jaar" in plaats van "record low").
- **Kalibreren leest de verschillen tussen rollen** als signaal.
- **MiniBench**: CLAUDE.md laat de run eerst MiniBench proberen. Inschrijven is
  niet nodig; abot_v0 heeft daar al voorspelrecht. De ronde van december sloot
  op 16-12, dus er zijn nu geen open vragen.

## Proefrun

Eén vraag, de eerste meerkeuzevraag van de bot: 46223, winnende partij in 2028.

| Rol | Democraten | Republikeinen | Other |
| --- | --- | --- | --- |
| buitenkant | 52% | 46% | 2% |
| binnenkant | 62% | 36% | 2% |
| tegenspraak | 62% | 36% | 2% |
| ingediend | 59% | 39% | 2% |

De buitenkant wijkt nu echt af (10 punten), precies door het nieuws dat hij niet
kreeg. **De tegenspraak kwam op exact hetzelfde uit als de binnenkant**: hij
noemde het tegenargument en ging daarna terug naar de marktprijs. Eén vraag is
te weinig om de rol aan te passen; als dit de komende runs zo blijft, moet de
tegenspraak een vaste opdracht krijgen (bijvoorbeeld: begin bij het basiscijfer
en negeer marktprijzen).

## Wat je van de meting mag verwachten

MiniBench-vragen komen na ongeveer twee weken uit; bij 4 vragen per run en drie
runs per week zijn er begin februari zo'n 50 uitgekomen vragen. Daarmee zie je
grote verschillen en fouten, geen kleine. De gepaarde opzet per rol helpt, maar
blijf voorzichtig met conclusies onder de 30 vragen.

De vier vragen uit fase 2 lopen nog; alleen 43327 staat volledig in het
JSONL-logboek (de andere drie hebben alleen medianen per schatter).

## Nog open

- Automatische runs: geplande taak "Metaculus-run", ma/wo/vr 18:46 (Amsterdam), elke run een nieuwe sessie
  die zijn logboek naar de branch `claude/bot-runs` pusht. Staat uit tot 27 december 2026 (Wouter heeft de
  week ervoor zijn volledige limiet nodig); eerste run maandag 28 december.
- Groepsvragen: naar voren gehaald en gebouwd op 17 december (`metac open`/`show` tonen ze, `metac submit
  --group-file` dient alle open deelvragen in één keer in, logboek per deelvraag met `sub`). Nog niet live
  ingediend; de eerste komt in een gewone run.

## Backtest: gebouwd, maar geblokkeerd

`metac news --before`, `metac backtest` en de skill backtesten staan klaar. Maar bij uitgekomen vragen geeft
Metaculus dit bot-account alleen titel en type: geen beschrijving, resolutiecriteria, opties of uitkomst (getest
op het herfst- en zomertoernooi en op een vraag buiten toernooien). Voor een echte backtest is ruimere
API-toegang nodig (api-requests@metaculus.com).

Mogelijk geldt dit ook voor onze eigen uitgekomen vragen. Dan kan `metac score` de rollen niet scoren en blijft
alleen de officiële score uit `metac results` over. Dat blijkt rond 31 december (vraag 43323).
- Verbruik per run meten: vóór en na de eerste automatische run de gebruikspagina bekijken.
