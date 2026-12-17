---
name: voorspellen
description: Laat drie schatters met elk een eigen rol en eigen invoer een voorspelling maken op basis van het onderzoeksdossier. Gebruik na de skill onderzoek.
---

# Voorspellen

Drie schatters met hetzelfde dossier en hetzelfde model komen bijna op dezelfde getallen uit (fase 2). Daarom krijgt elke schatter een andere rol en andere invoer.

| Rol | Invoer |
| --- | --- |
| `buitenkant` | vraaganalyse + alleen de sectie **Buitenkant** van het dossier |
| `binnenkant` | vraaganalyse + volledig dossier |
| `tegenspraak` | vraaganalyse + volledig dossier |

1. Start drie `schatter`-subagents tegelijk. Begin elke prompt met `ROL: <rol>` en geef precies de invoer uit de tabel. De buitenkant krijgt dus geen nieuws, geen marktprijzen en geen huidige stand.
2. Geef ze **niet** elkaars antwoord en geen eigen voorkeur mee.
3. Verzamel de drie antwoorden. Noteer per rol de voorspelling; die gaan apart het logboek in (skill indienen).
4. Is een antwoord onbruikbaar (geen getal, verkeerd formaat), start dan één vervangende schatter met dezelfde rol. Lukt dat ook niet, ga verder met twee en noteer welke rol ontbreekt.

Per vraagtype vraag je om:
- **Binair:** één kans tussen 0 en 1.
- **Numeriek, discreet of datum:** het 5e, 25e, 50e, 75e en 95e percentiel.
- **Meerkeuze:** een kans per optie, samen 1.

Details per type staan in [vraagtypes.md](vraagtypes.md).
