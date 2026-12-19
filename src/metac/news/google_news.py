"""Google News RSS: gratis, zonder sleutel, met koppen van gevestigde media.

Wat je krijgt: kop, naam en website van het medium, publicatiedatum, en een
link via news.google.com. Geen artikeltekst. De link is een Google-doorverwijzing
die zonder JavaScript niet naar het artikel leidt; zoek de kop daarom op met
WebSearch om het originele artikel te openen.

Let op de voorwaarden in de feed zelf: bedoeld voor persoonlijk, niet-commercieel
gebruik in een feedlezer. Voor dit leerproject gebruiken we hem spaarzaam.

Eigenaardigheden waar deze module mee omgaat:
- Resultaten komen op relevantie, niet op datum; we sorteren zelf.
- Elke kop eindigt op ` - <medium>`; dat halen we eraf, het medium staat apart.
- Een periode gaat via `when:<n>d` in de zoekopdracht.
- XML van buiten lezen we met defusedxml, niet met de standaardbibliotheek,
  zodat een kwaadaardige feed geen entity-expansie kan uitlokken.
"""

from __future__ import annotations

import time
import urllib.parse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from . import http
from .base import Article, NewsError, Transport, check_args, drop_after, parse_before, window

API_URL = "https://news.google.com/rss/search"
RETRY_WAITS = (2.0, 5.0)
RETRYABLE = http.RETRYABLE


def _busy(status: int, _text: str) -> bool:
    return status in (429, 503, RETRYABLE)


def _iso(pub_date: str) -> str:
    """`Thu, 17 Dec 2026 12:29:08 GMT` -> `2026-12-17T12:29:08Z`."""
    try:
        dt = parsedate_to_datetime(pub_date)
    except (TypeError, ValueError):
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _strip_outlet(title: str, outlet: str) -> str:
    suffix = f" - {outlet}"
    if outlet and title.endswith(suffix):
        return title[: -len(suffix)].rstrip()
    return title


def _domain(url: str) -> str:
    host = urllib.parse.urlparse(url or "").hostname or ""
    return host.removeprefix("www.")


class GoogleNewsSource:
    name = "google"

    def __init__(
        self,
        transport: Transport | None = None,
        language: str = "en-US",
        country: str = "US",
        retry_waits: tuple[float, ...] = RETRY_WAITS,
        sleep=time.sleep,
    ) -> None:
        self._transport = transport or http.default_transport
        self.language = language
        self.country = country
        self._retry_waits = tuple(retry_waits)
        self._sleep = sleep

    def _url(self, query: str, days: int, before=None) -> str:
        if before is None:
            q = f"{query} when:{days}d"
        else:
            start, end = window(days, before)
            q = f"{query} after:{start.isoformat()} before:{end.isoformat()}"
        params = {
            "q": q,
            "hl": self.language,
            "gl": self.country,
            "ceid": f"{self.country}:{self.language.split('-')[0]}",
        }
        return f"{API_URL}?{urllib.parse.urlencode(params)}"

    def search(self, query: str, days: int = 30, limit: int = 10, before: str | None = None) -> list[Article]:
        query, days, limit = check_args(query, days, limit)
        cutoff = parse_before(before)
        url = self._url(query, days, cutoff)
        headers = {"User-Agent": http.USER_AGENT, "Accept": "application/rss+xml"}

        status, text, tries = http.get_with_retries(
            lambda: self._transport(url, headers), _busy, self._retry_waits, self._sleep
        )
        if _busy(status, text):
            raise NewsError(f"Google News is niet bereikbaar na {tries} pogingen ({status}). Ga verder met WebSearch.")
        if status >= 400:
            raise NewsError(f"Google News gaf {status}: {text[:300]}")
        try:
            root = ElementTree.fromstring(text)
        except (ElementTree.ParseError, DefusedXmlException) as exc:
            raise NewsError(f"Google News gaf geen geldige feed: {exc}") from None

        language = self.language.split("-")[0].lower()
        articles: list[Article] = []
        seen: set[str] = set()
        for item in root.iterfind("./channel/item"):
            source_el = item.find("source")
            outlet = (source_el.text or "").strip() if source_el is not None else ""
            outlet_url = source_el.get("url", "") if source_el is not None else ""
            title = _strip_outlet(" ".join((item.findtext("title") or "").split()), outlet)
            link = (item.findtext("link") or "").strip()
            key = title.lower()
            if not title or not link or key in seen:
                continue
            seen.add(key)
            articles.append(
                Article(
                    title=title,
                    url=link,
                    published=_iso(item.findtext("pubDate") or ""),
                    source=_domain(outlet_url) or outlet,
                    language=language,
                )
            )
        # ISO-tijden in UTC sorteren als tekst goed; onbekende datums achteraan.
        articles.sort(key=lambda a: a.published or "", reverse=True)
        return drop_after(articles, cutoff)[:limit]
