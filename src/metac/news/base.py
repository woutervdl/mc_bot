"""Het contract dat elke nieuwsbron volgt."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, Protocol, runtime_checkable

# (url, headers) -> (status, body). Zelfde idee als in de Metaculus-client:
# tests geven een nep-transport mee, zodat er nooit netwerk nodig is.
Transport = Callable[[str, dict], tuple[int, bytes]]

MAX_DAYS = 90
MAX_LIMIT = 50


class NewsError(RuntimeError):
    """Een fout van of bij het praten met een nieuwsbron."""


@dataclass(frozen=True)
class Article:
    title: str
    url: str
    published: str  # ISO 8601 in UTC, bijvoorbeeld 2026-12-17T08:30:00Z; leeg als onbekend
    source: str  # domein of naam van het medium
    summary: str = ""  # leeg bij bronnen die alleen koppen geven (zoals GDELT)
    language: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@runtime_checkable
class NewsSource(Protocol):
    name: str

    def search(self, query: str, days: int = 30, limit: int = 10) -> list[Article]:
        """Recente artikelen over `query`, nieuwste eerst, hooguit `limit` stuks."""
        ...


def check_args(query: str, days: int, limit: int) -> tuple[str, int, int]:
    """Gedeelde invoercontrole, zodat elke bron dezelfde grenzen heeft."""
    query = (query or "").strip()
    if not query:
        raise NewsError("Lege zoekopdracht.")
    if not 1 <= days <= MAX_DAYS:
        raise NewsError(f"days moet tussen 1 en {MAX_DAYS} liggen.")
    if not 1 <= limit <= MAX_LIMIT:
        raise NewsError(f"limit moet tussen 1 en {MAX_LIMIT} liggen.")
    return query, days, limit
