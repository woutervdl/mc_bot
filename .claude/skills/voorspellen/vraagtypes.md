# Vraagtypes

## Binair
Kans dat de vraag met JA uitkomt.

## Numeriek en discreet
Geef percentielen. Let op open of gesloten grenzen: bij een gesloten grens kan er geen waarschijnlijkheid buiten de grens liggen. Wees ruim in de staarten; te smalle verdelingen worden zwaar afgestraft.

De vijf percentielen moeten strikt oplopen. Bij een discrete vraag met veel kans op één of twee uitkomsten: vraag de schatter ook om een kans per uitkomst en gebruik tussenwaarden (4.2, 4.8) in plaats van gelijke getallen (4,4,5). Een schatter gaf in de eerste run `4,5,4.8,5,6` en moest vervangen worden.

## Datum
Laat de schatter datums geven als JJJJ-MM-DD, plus de kans dat het vóór de bovengrens gebeurt. Percentielen voorbij een open bovengrens mogen; die kans valt dan in de uitkomst "na de bovengrens". De CLI rekent datums zelf om naar unix-tijd.

## Meerkeuze
Geef elke optie minstens 1%. Een optie op 0% die toch uitkomt, kost veel punten.

## Groepsvraag
Eén post met meerdere deelvragen van hetzelfde type, elk met een eigen `label` (bijvoorbeeld jaren of drempels).
`metac show` geeft per deelvraag het label, de status en bij continue deelvragen de schaal.
- Voorspel alleen de **open** deelvragen, en allemaal: een ontbrekende deelvraag kost punten en de CLI weigert hem.
- Vraag de schatter om één regel per deelvraag: `VOORSPELLING <label>: <waarde>`.
- Let op samenhang: bij oplopende drempels of periodes ("vóór 2027", "vóór 2028") moeten kansen oplopen;
  bij cumulatieve tijdvakken kan een latere periode niet minder waarschijnlijk zijn dan een eerdere als die erin zit.
