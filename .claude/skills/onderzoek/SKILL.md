---
name: onderzoek
description: Doe gericht onderzoek naar een Metaculus-vraag nadat die gelezen is. Levert een kort onderzoeksdossier met basiscijfers, recent nieuws en bronnen.
---

# Onderzoek

Doel: een dossier van hooguit 400 woorden in twee gescheiden secties. De schatter `buitenkant` krijgt alleen de eerste sectie; houd daar dus elk nieuws en elke actuele stand uit.

## Werkwijze
1. **Basiscijfer eerst.** Zoek hoe vaak dit soort gebeurtenis historisch voorkomt. Noteer de referentieklasse en het getal.
2. **Actuele stand.** Zoek nieuws van de afgelopen 30 dagen met `metac news "<zoekopdracht>" --days 30`, en vul aan met WebSearch. Zie hieronder.
3. **Resolutiebron.** Open de bron die de vraag beslist en noteer de huidige waarde of stand.
4. **Markten.** Staat dezelfde vraag op Polymarket, Manifold of Kalshi, noteer dan die kans.
5. **Verduidelijkingen.** Draai `metac comments <id>` als de vraaganalyse twijfel over de resolutie noemt. Medewerkers van Metaculus leggen daar uit hoe randgevallen tellen.
6. Stop na ongeveer acht zoekopdrachten. Meer zoeken kost limiet en levert zelden iets op.

## Nieuws zoeken met `metac news`
- Geeft kop, url, datum en medium als JSON, nieuwste eerst. Welke leverancier erachter zit (standaard Google News, anders GDELT) maakt voor deze werkwijze niet uit.
- Een kop is geen bron. Open een artikel voordat je het in het dossier noemt; neem alleen op wat je echt gelezen hebt.
- Google News-links (`news.google.com/rss/articles/...`) zijn doorverwijzingen die je niet kunt openen. Zoek de kop met WebSearch op, eventueel met het domein uit `source`, en open het originele artikel.
- Zet woordgroepen tussen dubbele aanhalingstekens: `metac news '"Bank of England" rate'`.
- Gebruik `metac news` hooguit twee keer per vraag. Elke aanroep telt mee voor de acht zoekopdrachten.
- Geeft `metac news` een fout, ga dan verder met WebSearch, of probeer één keer `--source gdelt`.

## Dossierformat
```
## Buitenkant
Referentieklasse: ...
Basiscijfer: ... (met bron)
Tijdsduur: hoeveel tijd de vraag nog loopt

## Binnenkant
Huidige stand: ...
Belangrijkste nieuws (met datum): ...
Marktprijzen: ...
Verduidelijkingen van Metaculus: ...
Onzekerheden: ...

## Bronnen
[titel](url), ...
```

Schrijf feiten en getallen, geen kwalificaties. In fase 2 liet de zin "every pollster shows a record low" alle drie de schatters precies dezelfde kant op schuiven. Schrijf liever "laatste peiling -23,3 (16-12), laagste waarde dit jaar".

Geef geen kans in het dossier. Dat is het werk van de schatters, en een getal hier zou hen beïnvloeden.
