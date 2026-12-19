# mc_bot

Voorspellingsbot voor de [Metaculus FutureEval](https://www.metaculus.com/futureeval/participate/)-bottoernooien.
Eén algemene agent (Claude Code) met skills; Python-code praat met Metaculus.

## Opbouw

| Pad | Inhoud |
| --- | --- |
| `CLAUDE.md` | Vaste regels voor elke run |
| `.claude/skills/` | Eén skill per stap: vraag-lezen, onderzoek, voorspellen, kalibreren, indienen, evalueren |
| `.claude/agents/schatter.md` | Subagent voor één onafhankelijke schatting |
| `.claude/hooks/guard.py` | Harde regels: geen directe API-aanroepen, geen tokens tonen, geen inzending zonder opmerking |
| `src/metac/` | Python: API-client, validatie, CDF-opbouw, budget, CLI en MCP-server |
| `reservebot/` | Docker-image en uitleg van de reservebot (`metac-reserve`, draait via GitHub Actions) |
| `notes/` | Logboek en weekrapporten, voor Obsidian |

## Lokaal draaien

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
metac submit 1 --binary 0.4 --comment-file opmerking.md --dry-run
```

Of in Docker (zie `Dockerfile`; VS Code kan ook `.devcontainer/` openen):

```bash
docker build -t mc_bot-dev .
docker run --rm mc_bot-dev                                  # tests
docker run --rm --env-file .env mc_bot-dev metac whoami     # CLI
```

Zet je token in `.env` (zie `.env.example`). Dat bestand wordt nooit gecommit.
In de Claude-cloudomgeving staat het token als network secret voor
`www.metaculus.com`, header `Authorization`, met als waarde `Token <token>`.
Dan is `METACULUS_TOKEN` niet nodig.

## De CLI

Ids zijn post-ids: het getal in `metaculus.com/questions/<id>/`.

| Commando | Wat het doet |
| --- | --- |
| `metac whoami` | Test de verbinding en laat zien welk account bij het token hoort |
| `metac budget` | Hoeveel vragen deze run mag verwerken |
| `metac open [--all] [--closing-within UUR]` | Open vragen in `MC_TOURNAMENTS` die nog geen voorspelling hebben, eventueel alleen die binnen zoveel uur sluiten |
| `metac show <id>` | Volledige vraag, inclusief bereik en opties |
| `metac news "<zoekopdracht>" [--days 30] [--limit 10] [--before JJJJ-MM-DD]` | Recent nieuws uit de ingestelde nieuwsbron; met `--before` alleen nieuws van vóór die datum |
| `metac backtest [--tournament ...] [--limit 10]` | Uitgekomen vragen zonder uitkomst, om achteraf te voorspellen (skill backtesten) |
| `metac results [--since JJJJ-MM-DD] [--limit 20]` | Uitgekomen vragen met eigen voorspelling, uitkomst en score |
| `metac coverage [--tournament minibench] [--days 7]` | Hoeveel toernooivragen openden en op hoeveel de bot voorspelde, per dag |
| `metac watch [--max-per-day 8]` | Check zonder Claude voor de workflow Bot-run: open toernooivragen en ruimte onder het dagplafond |
| `metac comments <id>` | Opmerkingen van Metaculus-medewerkers (verduidelijkingen over de resolutie) |
| `metac log --file r.json` | Alle schattingen van één voorspelling in `notes/logboek/voorspellingen.jsonl` |
| `metac score` | Eigen log-score per schatterrol op uitgekomen vragen uit dat logboek |
| `metac submit <id> ... --dry-run` | Alleen lokaal valideren |
| `metac submit <id> ... --preview` | Vraag ophalen en inzending opbouwen, niets versturen |
| `metac submit <id> ...` | Voorspelling plus privé-opmerking indienen |

Groepsvragen (meerdere deelvragen in één post) gaan met `--group-file`: JSON met per open deelvraag
`{"binary": p}`, `{"percentiles": [...]}` of `{"options": {...}}`, met het label uit `metac show`.

Voorspellingen: `--binary 0.37`, `--percentiles P5,P25,P50,P75,P95` (numeriek,
discreet en datum, bij datumvragen als JJJJ-MM-DD; de client bouwt daar zelf de CDF van) of
`--options "A=0.5; B=0.3; C=0.2"` (namen precies zoals in `metac show`).

**Veiligheid:** `metac submit` weigert elke vraag buiten `MC_TOURNAMENTS`.
Standaard is dat alleen `bot-testing-area`, het oefentoernooi. Voor MiniBench
of het seizoenstoernooi zet je bijvoorbeeld `MC_TOURNAMENTS="minibench"`.

## Nieuwsbronnen

`metac news` en de MCP-tool `search_news` praten met een uitwisselbare bron in
`src/metac/news/`. Elke bron is een klasse met een `name` en één methode
`search(query, days, limit)` die `Article`s teruggeeft (kop, url, datum, bron,
optioneel samenvatting). Kiezen gaat met `MC_NEWS_SOURCE` of `--source`.

| Bron | Kosten | Sleutel | Wat je krijgt |
| --- | --- | --- | --- |
| `google` (standaard) | gratis | geen | Google News RSS: koppen, medium en datum; link is een Google-doorverwijzing |
| `gdelt` | gratis | geen | koppen, url en domein; vanuit de cloud traag en vaak overbelast |

Geen van beide geeft artikeltekst: open het artikel zelf voordat je het noemt.
De Google News-feed is volgens zijn eigen voorwaarden bedoeld voor persoonlijk,
niet-commercieel gebruik; gebruik hem spaarzaam.

Een bron toevoegen (bijvoorbeeld AskNews): maak `src/metac/news/asknews.py` met
een klasse die sleutels uit de omgeving leest en `http.default_transport`
als standaardtransport gebruikt, zet hem in `SOURCES` in
`src/metac/news/__init__.py` en schrijf tests met een nep-transport zoals in
`tests/test_news.py`. CLI, MCP-server en skills hoeven niet te veranderen.

In de cloudomgeving moet de host van de bron in het netwerkbeleid staan; voor
Google News is dat `news.google.com`, voor GDELT `api.gdeltproject.org`.

## MCP-server

`metac-mcp` start een MCP-server (stdio) met dezelfde functies als tools:
`budget`, `open_questions`, `get_question`, `search_news`, `staff_comments`, `my_results` en `submit_forecast`. Hij gebruikt
dezelfde client en dezelfde regels. Installeren met `pip install -e ".[mcp]"`.
Om hem in Claude Code te gebruiken: `claude mcp add metac -- metac-mcp`.
