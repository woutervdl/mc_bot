---
name: voorspellen
description: Laat drie onafhankelijke schatters een voorspelling maken op basis van het onderzoeksdossier. Gebruik na de skill onderzoek.
---

# Voorspellen

1. Start drie `schatter`-subagents tegelijk. Geef elk exact dezelfde invoer: de vraaganalyse en het onderzoeksdossier.
2. Geef ze **niet** elkaars antwoord en geen eigen voorkeur mee. De waarde zit in onafhankelijkheid.
3. Verzamel de drie antwoorden in het formaat dat de schatter teruggeeft.
4. Is een antwoord onbruikbaar (geen getal, verkeerd formaat), start dan één vervangende schatter. Lukt dat ook niet, ga verder met twee.

Per vraagtype vraag je om:
- **Binair:** één kans tussen 0 en 1.
- **Numeriek of discreet:** het 5e, 25e, 50e, 75e en 95e percentiel.
- **Meerkeuze:** een kans per optie, samen 1.

Details per type staan in [vraagtypes.md](vraagtypes.md).
