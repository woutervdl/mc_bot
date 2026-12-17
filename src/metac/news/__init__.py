"""Uitwisselbare nieuwsbronnen.

Elke bron implementeert hetzelfde kleine contract (`NewsSource`): één methode
`search(query, days, limit)` die een lijst `Article`s teruggeeft. De rest van de
bot (CLI, MCP-server, skills) praat alleen met dat contract, nooit met een
specifieke leverancier.

Welke bron gebruikt wordt, bepaalt `MC_NEWS_SOURCE` (standaard `google`), of
`--source` op de opdrachtregel. Een nieuwe bron toevoegen:

1. Maak `src/metac/news/<naam>.py` met een klasse die `name` en `search` heeft.
2. Zet hem in `SOURCES` hieronder.
3. Gebruik `http.default_transport` als standaard en geef tests een nep-transport
   mee (zie `tests/test_news.py`). Zo bereikt geen test ooit het netwerk.
"""

from __future__ import annotations

import os
from typing import Callable

from .base import Article, NewsError, NewsSource
from .gdelt import GdeltSource
from .google_news import GoogleNewsSource

DEFAULT_SOURCE = "google"

# naam -> fabriek zonder argumenten. Een fabriek mag configuratie (sleutels)
# uit de omgeving lezen en NewsError geven als die ontbreekt.
SOURCES: dict[str, Callable[[], NewsSource]] = {
    "google": GoogleNewsSource,
    "gdelt": GdeltSource,
}


def configured_source_name() -> str:
    return os.environ.get("MC_NEWS_SOURCE", "").strip().lower() or DEFAULT_SOURCE


def get_source(name: str | None = None) -> NewsSource:
    """De nieuwsbron met deze naam, of die uit MC_NEWS_SOURCE."""
    key = (name or configured_source_name()).strip().lower()
    factory = SOURCES.get(key)
    if factory is None:
        known = ", ".join(sorted(SOURCES))
        raise NewsError(f"Onbekende nieuwsbron '{key}'. Beschikbaar: {known}.")
    return factory()


def search(
    query: str, days: int = 30, limit: int = 10, source: str | None = None, before: str | None = None
) -> list[Article]:
    src = get_source(source)
    if before is None:  # bronnen van derden hoeven `before` niet te kennen
        return src.search(query, days=days, limit=limit)
    return src.search(query, days=days, limit=limit, before=before)


__all__ = ["Article", "NewsError", "NewsSource", "SOURCES", "get_source", "search", "configured_source_name"]
