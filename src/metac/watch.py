"""Goedkope check zonder Claude: moet er nu een bot-run starten?

De workflow `bot-run.yml` draait dit elk uur in GitHub Actions. Alleen als er open
toernooivragen zonder voorspelling zijn én het dagplafond nog niet bereikt is, start
de workflow Claude. Een lege check kost zo niets van de Claude-limiet."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

LOGBOOK_DIR = Path("notes/logboek")
DEFAULT_MAX_PER_DAY = 8


def done_today(logbook_dir: Path, today: date) -> int:
    """Aantal logregels van vandaag in `notes/logboek/<jjjj-mm>.md`.

    Elke verwerkte vraag krijgt één tabelregel die begint met `| <datum> |` (skill indienen)."""
    path = logbook_dir / f"{today:%Y-%m}.md"
    if not path.exists():
        return 0
    pattern = re.compile(rf"^\|\s*{today.isoformat()}\s*\|", re.MULTILINE)
    return len(pattern.findall(path.read_text(encoding="utf-8")))


def plan(open_count: int, done: int, max_per_day: int, max_per_run: int) -> dict:
    """Hoeveel vragen de run nu mag doen, en waarom (niet)."""
    room = max(max_per_day - done, 0)
    allowed = min(open_count, room, max(max_per_run, 0))
    if open_count == 0:
        reason = "geen open toernooivragen zonder voorspelling"
    elif room == 0:
        reason = f"dagplafond bereikt ({done}/{max_per_day})"
    else:
        reason = f"{allowed} van {open_count} open vragen (vandaag al {done}/{max_per_day})"
    return {"open": open_count, "done_today": done, "questions": allowed, "start": allowed > 0, "reason": reason}
