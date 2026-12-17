"""GDELT DOC 2.0: gratis, zonder sleutel, wereldwijd nieuws vanaf 2017.

Documentatie: https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/

Wat je krijgt: kop, url, datum, domein en taal. Geen artikeltekst en geen
samenvatting; open een artikel zelf voordat je het als bron noemt.

Eigenaardigheden waar deze module mee omgaat:
- GDELT vraagt om hooguit één verzoek per vijf seconden en antwoordt anders met
  platte tekst in plaats van JSON. We wachten tussen verzoeken en proberen één
  keer opnieuw.
- Een ongeldige zoekopdracht (te kort woord, losse OR) geeft ook platte tekst;
  die tonen we als foutmelding.
- Hetzelfde persbericht staat vaak op tientallen sites; we ontdubbelen op kop.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .base import Article, NewsError, Transport, check_args

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
MIN_INTERVAL = 5.0  # seconden tussen verzoeken, op verzoek van GDELT
MAX_RECORDS = 250


def _urllib_transport(url: str, headers: dict) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise NewsError(f"GDELT niet bereikbaar: {exc.reason}") from exc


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
        sleep=time.sleep,
        clock=time.monotonic,
    ) -> None:
        self._transport = transport or _urllib_transport
        self.language = language
        self._min_interval = min_interval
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
            return self._transport(url, {"User-Agent": "mc_bot/0.1", "Accept": "application/json"})
        finally:
            self._last = self._clock()

    def search(self, query: str, days: int = 30, limit: int = 10) -> list[Article]:
        query, days, limit = check_args(query, days, limit)
        params = {
            "query": self._build_query(query),
            "mode": "artlist",
            "format": "json",
            "sort": "datedesc",
            "timespan": f"{days}d",
            # Ruim ophalen, want na ontdubbelen blijft er minder over.
            "maxrecords": min(MAX_RECORDS, limit * 3),
        }
        url = f"{API_URL}?{urllib.parse.urlencode(params)}"

        for attempt in range(2):
            status, raw = self._get(url)
            text = raw.decode("utf-8", errors="replace").strip() if raw else ""
            rate_limited = status == 429 or "limit requests" in text.lower()
            if rate_limited and attempt == 0:
                continue  # _get wacht vanzelf het interval af
            break

        if rate_limited:
            raise NewsError("GDELT geeft een rate limit; probeer het over een minuut opnieuw.")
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
            title = " ".join((item.get("title") or "").split())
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
            if len(articles) >= limit:
                break
        return articles
