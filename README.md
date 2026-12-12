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
| `reservebot/` | Docker-reservebot (fase 4) |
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
| `metac open [--all]` | Open vragen in `MC_TOURNAMENTS` die nog geen voorspelling hebben |
| `metac show <id>` | Volledige vraag, inclusief bereik en opties |
| `metac submit <id> ... --dry-run` | Alleen lokaal valideren |
| `metac submit <id> ... --preview` | Vraag ophalen en inzending opbouwen, niets versturen |
| `metac submit <id> ...` | Voorspelling plus privé-opmerking indienen |

Voorspellingen: `--binary 0.37`, `--percentiles P5,P25,P50,P75,P95` (numeriek,
discreet en datum; de client bouwt daar zelf de CDF van) of
`--options "A=0.5; B=0.3; C=0.2"` (namen precies zoals in `metac show`).

**Veiligheid:** `metac submit` weigert elke vraag buiten `MC_TOURNAMENTS`.
Standaard is dat alleen `bot-testing-area`, het oefentoernooi. Voor MiniBench
of het seizoenstoernooi zet je bijvoorbeeld `MC_TOURNAMENTS="minibench"`.

## MCP-server

`metac-mcp` start een MCP-server (stdio) met dezelfde vier functies als tools:
`budget`, `open_questions`, `get_question` en `submit_forecast`. Hij gebruikt
dezelfde client en dezelfde regels. Installeren met `pip install -e ".[mcp]"`.
Om hem in Claude Code te gebruiken: `claude mcp add metac -- metac-mcp`.
