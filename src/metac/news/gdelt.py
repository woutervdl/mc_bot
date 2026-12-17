"""GDELT DOC 2.0: gratis, zonder sleutel, wereldwijd nieuws vanaf 2017.

Documentatie: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/

Wat je krijgt: kop, url, datum, domein en taal. Geen artikeltekst en geen
samenvatting; open een artikel zelf voordat je het als bron noemt.

Eigenaardigheden waar deze module mee omgaat:
- GDELT vraagt om hooguit één verzoek per vijf seconden en antwoordt anders met
  429 of platte tekst in plaats van JSON. Vanuit de cloud delen we een IP-adres
  met anderen, dus ook een rustige bot krijgt dat geregeld (live gemeten op
  17 december 2026: 2 van 8 verzoeken met 25 seconden ertussen slaagden, de rest
  gaf 429 of een verbroken verbinding). We proberen daarom vaker opnieuw, met
  oplopende wachttijd.
- Een ongeldige zoekopdracht (te kort woord, losse OR) geeft ook platte tekst;
  die tonen we als foutmelding.
- Hetzelfde persbericht staat vaak op tientallen sites; we ontdubbelen op kop.
- Koppen hebben spaties rond leestekens (`rise , 0 . 25 %`); die halen we weg.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse

from . import http
from .base import Article, NewsError, Transport, check_args, drop_after, parse_before, window

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
MIN_INTERVAL = 5.0  # seconden tussen verzoeken, op verzoek van GDELT
MAX_RECORDS = 250
RETRY_WAITS = (5.0, 10.0, 20.0)  # wachttijd voor herpoging 1, 2 en 3
RETRYABLE = http.RETRYABLE


_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.:;!?%)])")
_SPLIT_DECIMAL = re.compile(r"(\d)\. (\d)")


def clean_title(title: str) -> str:
    """GDELT zet spaties rond leestekens: `rise , 0 . 25 %` -> `rise, 0.25%`."""
    t = " ".join((title or "").split())
    t = _SPACE_BEFORE_PUNCT.sub(r"\1", t)
    return _SPLIT_DECIMAL.sub(r"\1.\2", t)


def _busy(status: int, text: str) -> bool:
    """GDELT meldt een rate limit als 429, als platte tekst of door de verbinding te verbreken."""
    return status in (429, RETRYABLE) or "limit requests" in text.lower()


def _iso(seendate: str) -> str:
    """`20261217T083000Z` -> `2026-12-17T08:30:00Z`."""
    s = (seendate or "").strip()
    if len(s) == 16 and s[8] == "T" and s.endswith("Z"):
        return f"{s[0:4]}-{s[4:6]}-{s[6:8]}T{s[9:11]}:{s[11:13]}:{s[13:15]}Z"
    return s


class GdeltSource:
    name = "gdelt"

    def __init__(
        self,
        transport: Transport | None = None,
        language: str | None = "english",
        min_interval: float = MIN_INTERVAL,
        retry_waits: tuple[float, ...] = RETRY_WAITS,
        sleep=time.sleep,
        clock=time.monotonic,
    ) -> None:
        self._transport = transport or http.default_transport
        self.language = language
        self._min_interval = min_interval
        self._retry_waits = tuple(retry_waits)
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None

    def _build_query(self, query: str) -> str:
        if self.language and "sourcelang:" not in query.lower():
            return f"{query} sourcelang:{self.language}"
        return query

    def _get(self, url: str) -> tuple[int, bytes]:
        if self._last is not None:
            wait = self._min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        try:
            return self._transport(url, {"User-Agent": http.USER_AGENT, "Accept": "application/json"})
        finally:
            self._last = self._clock()

    def search(self, query: str, days: int = 30, limit: int = 10, before: str | None = None) -> list[Article]:
        query, days, limit = check_args(query, days, limit)
        cutoff = parse_before(before)
        params = {
            "query": self._build_query(query),
            "mode": "artlist",
            "format": "json",
            "sort": "datedesc",
            # Ruim ophalen, want na ontdubbelen blijft er minder over.
            "maxrecords": min(MAX_RECORDS, limit * 3),
        }
        if cutoff is None:
            params["timespan"] = f"{days}d"
        else:
            start, end = window(days, cutoff)
            params["startdatetime"] = start.strftime("%Y%m%d000000")
            params["enddatetime"] = end.strftime("%Y%m%d000000")
        url = f"{API_URL}?{urllib.parse.urlencode(params)}"

        status, text, tries = http.get_with_retries(
            lambda: self._get(url),
            _busy,
            self._retry_waits,
            self._sleep,
        )
        if _busy(status, text):
            raise NewsError(
                f"GDELT is overbelast of weigert ons (rate limit) na {tries} pogingen. "
                "Ga verder met WebSearch of probeer het over een paar minuten opnieuw."
            )
        if status >= 400:
            raise NewsError(f"GDELT gaf {status}: {text[:300]}")
        if not text:
            return []  # GDELT geeft een lege body als er niets gevonden is
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise NewsError(f"GDELT weigerde de zoekopdracht: {text[:300]}") from None

        articles: list[Article] = []
        seen: set[str] = set()
        for item in data.get("articles") or []:
            title = clean_title(item.get("title") or "")
            url_ = item.get("url") or ""
            key = title.lower()
            if not title or not url_ or key in seen:
                continue
            seen.add(key)
            articles.append(
                Article(
                    title=title,
                    url=url_,
                    published=_iso(item.get("seendate", "")),
                    source=item.get("domain") or "",
                    language=(item.get("language") or "").lower(),
                )
            )
        return drop_after(articles, cutoff)[:limit]
