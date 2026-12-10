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
| `src/metac/` | Python: validatie, budget, CLI; API-client volgt in fase 1 |
| `reservebot/` | Docker-reservebot (fase 4) |
| `notes/` | Logboek en weekrapporten, voor Obsidian |

## Lokaal draaien

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
metac submit 1 --binary 0.4 --comment-file opmerking.md --dry-run
```

Zet je token in `.env` (zie `.env.example`). Dat bestand wordt nooit gecommit.
