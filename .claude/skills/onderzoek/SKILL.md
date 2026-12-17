---
name: onderzoek
description: Doe gericht onderzoek naar een Metaculus-vraag nadat die gelezen is. Levert een kort onderzoeksdossier met basiscijfers, recent nieuws en bronnen.
---

# Onderzoek

Doel: een dossier van hooguit 400 woorden waar drie schatters onafhankelijk mee kunnen werken.

## Werkwijze
1. **Basiscijfer eerst.** Zoek hoe vaak dit soort gebeurtenis historisch voorkomt. Noteer de referentieklasse en het getal.
2. **Actuele stand.** Zoek nieuws van de afgelopen 30 dagen met `metac news "<zoekopdracht>" --days 30`, en vul aan met WebSearch. Zie hieronder.
3. **Resolutiebron.** Open de bron die de vraag beslist en noteer de huidige waarde of stand.
4. **Markten.** Staat dezelfde vraag op Polymarket, Manifold of Kalshi, noteer dan die kans.
5. Stop na ongeveer acht zoekopdrachten. Meer zoeken kost limiet en levert zelden iets op.

## Nieuws zoeken met `metac news`
- Geeft kop, url, datum en medium als JSON, nieuwste eerst. Welke leverancier erachter zit (standaard Google News, anders GDELT) maakt voor deze werkwijze niet uit.
- Een kop is geen bron. Open een artikel voordat je het in het dossier noemt; neem alleen op wat je echt gelezen hebt.
- Google News-links (`news.google.com/rss/articles/...`) zijn doorverwijzingen die je niet kunt openen. Zoek de kop met WebSearch op, eventueel met het domein uit `source`, en open het originele artikel.
- Zet woordgroepen tussen dubbele aanhalingstekens: `metac news '"Bank of England" rate'`.
- Gebruik `metac news` hooguit twee keer per vraag. Elke aanroep telt mee voor de acht zoekopdrachten.
- Geeft `metac news` een fout, ga dan verder met WebSearch, of probeer één keer `--source gdelt`.

## Dossierformat
```
Basiscijfer: ...
Huidige stand: ...
Belangrijkste nieuws (met datum): ...
Marktprijzen: ...
Onzekerheden: ...
Bronnen: [titel](url), ...
```

Geef geen kans in het dossier. Dat is het werk van de schatters, en een getal hier zou hen beïnvloeden.
