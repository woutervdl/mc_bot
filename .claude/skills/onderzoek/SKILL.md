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
- Geeft kop, url, datum en bron als JSON. Welke leverancier erachter zit (nu GDELT, gratis) maakt voor deze werkwijze niet uit.
- Een kop is geen bron. Open een artikel met WebFetch voordat je het in het dossier noemt; neem alleen op wat je echt gelezen hebt.
- Zet woordgroepen tussen dubbele aanhalingstekens: `metac news '"Bank of England" rate'`. Alternatieven tussen haakjes: `'(Starmer OR Labour) election'`. Woorden van minder dan drie letters weigert GDELT.
- Gebruik `metac news` hooguit twee keer per vraag, met je beste zoekopdracht. GDELT is vanuit de cloud traag en vaak overbelast: één aanroep kan anderhalve minuut duren door herpogingen. Elke aanroep telt mee voor de acht zoekopdrachten.
- Geeft `metac news` een fout, ga dan verder met WebSearch. Probeer het niet meteen opnieuw.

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
