"""Uitgekomen vragen van Polymarket, als bron voor backtests.

Metaculus verbergt uitkomsten voor bots; Polymarket niet. Deze module splitst wat
de schatters mogen zien van wat pas bij het scoren nodig is:

- `questions` geeft vragen **zonder** uitkomst en zonder prijs.
- `outcome` geeft uitkomst en marktprijs op de peildatum; alleen `metac score` gebruikt die.

Peildatum (`as_of`) is drie dagen na de opening. Nieuws van vóór `as_of` en de laatste
prijs vóór `as_of` 00:00 UTC beschrijven dan hetzelfde moment. Eerder kan niet: in de proef
van 30 december 2026 stonden nieuwe markten het eerste etmaal vaak op een lege beginprijs
rond 50%, die daarna zonder nieuws tientallen punten verschoof.

Keuzes tegen vertekening:
- Alleen vragen waarvan de geplande einddatum voorbij is. Anders tellen vooral vragen
  mee die vroeg op JA uitkwamen.
- Hooguit één vraag per event; opties van hetzelfde event hangen sterk samen.
- Een vaste, pseudo-willekeurige volgorde, zodat niet de grootste markten vooraan staan.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from .news import http

GAMMA_URL = "https://gamma-api.polymarket.com"
DATA_URL = "https://data-api.polymarket.com"
# Polymarket zit achter Cloudflare, dat de standaard-User-Agent van urllib kan weigeren.
HEADERS = {"Accept": "application/json", "User-Agent": "Mozilla/5.0 (compatible; python-client)"}
PAGE_SIZE = 100
MAX_PAGES = 40
RETRY_WAITS = (2.0, 10.0, 30.0)
WORKERS = 6  # dagen tegelijk ophalen
SETTLE_DAYS = 3  # zo lang na de opening zegt de prijs pas iets

# Onderwerpen die in MiniBench en het seizoenstoernooi niet of nauwelijks voorkomen.
SKIP_TAGS = frozenset({
    "sports", "esports", "games", "crypto-prices", "up-or-down", "recurring", "weather",
    "mentions", "mention-markets", "tweets-markets", "tweet-markets", "memecoins", "airdrops", "streamer", "live-streams",
})
SKIP_TITLE = re.compile(r"up or down|\btweets?\b|\bposts? from\b|\bsay\b.*\bduring\b|will .* say ", re.IGNORECASE)


class MarketError(RuntimeError):
    """Een fout van of bij het praten met Polymarket."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def _json_list(value) -> list:
    """Polymarket levert lijsten als JSON-tekst: '["Yes", "No"]'."""
    if isinstance(value, list):
        return value
    try:
        parsed = json.loads(value or "[]")
    except ValueError:
        return []
    return parsed if isinstance(parsed, list) else []


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _is_binary(market: dict) -> bool:
    return [str(x).lower() for x in _json_list(market.get("outcomes"))] == ["yes", "no"]


def resolution_of(market: dict) -> str | None:
    """'yes', 'no', 'annulled' (50/50), of None als de uitkomst nog niet vaststaat."""
    if not market.get("closed") or market.get("umaResolutionStatus") != "resolved" or not _is_binary(market):
        return None
    try:
        yes, no = (float(x) for x in _json_list(market.get("outcomePrices")))
    except ValueError:
        return None
    if yes > 0.99 and no < 0.01:
        return "yes"
    if no > 0.99 and yes < 0.01:
        return "no"
    return "annulled" if yes == no == 0.5 else None


def as_of_date(market: dict) -> date | None:
    opened = _day(market.get("startDate"))
    return opened + timedelta(days=SETTLE_DAYS) if opened else None


def is_suitable(market: dict, after: date, today: date, min_days: int, max_days: int) -> bool:
    as_of, end = as_of_date(market), _day(market.get("endDate"))
    if as_of is None or end is None or not _is_binary(market):
        return False
    if as_of - timedelta(days=SETTLE_DAYS) < after or end >= today or not min_days <= (end - as_of).days <= max_days:
        return False
    if market.get("gameStartTime") or market.get("sportsMarketType"):
        return False
    tags = {str(t.get("slug") or "").lower() for t in market.get("tags") or []}
    title = market.get("question") or ""
    return bool(title and market.get("description")) and not tags & SKIP_TAGS and not SKIP_TITLE.search(title)


def _event_key(market: dict) -> str:
    events = market.get("events") or []
    return str(events[0].get("id")) if events else f"market-{market['id']}"


def _order(market: dict) -> str:
    return hashlib.sha256(str(market["id"]).encode()).hexdigest()


class PolymarketClient:
    name = "polymarket"

    def __init__(self, transport=None, sleep=time.sleep) -> None:
        self._transport = transport or http.default_transport
        self._sleep = sleep

    def _get(self, base: str, path: str, params: dict | None = None):
        url = f"{base}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        status, text, _ = http.get_with_retries(
            lambda: self._transport(url, HEADERS),
            lambda s, _t: s in (429, 500, 502, 503, 504, http.RETRYABLE),
            RETRY_WAITS,
            self._sleep,
        )
        if status != 200:
            raise MarketError(f"Polymarket gaf {status} op {path}: {text[:200]}", status)
        try:
            return json.loads(text)
        except ValueError:
            raise MarketError(f"Polymarket gaf geen geldige JSON op {path}.") from None

    def _closed_on(self, day: date, after: date, min_volume: float) -> list[dict]:
        params = {
            "closed": "true",
            "uma_resolution_status": "resolved",
            "start_date_min": f"{after.isoformat()}T00:00:00Z",
            "end_date_min": f"{day.isoformat()}T00:00:00Z",
            "end_date_max": f"{day.isoformat()}T23:59:59Z",
            "volume_num_min": min_volume,
            "include_tag": "true",
            "limit": PAGE_SIZE,
        }
        out: list[dict] = []
        for _ in range(MAX_PAGES):
            data = self._get(GAMMA_URL, "/markets/keyset", params)
            out.extend(data.get("markets") or [])
            cursor = data.get("next_cursor")
            if not cursor:
                return out
            params["after_cursor"] = cursor
        # Stil afkappen zou de steekproef vertekenen.
        raise MarketError(f"Meer dan {MAX_PAGES * PAGE_SIZE} markten op {day}; verhoog --min-volume.")

    def _closed_markets(self, after: date, today: date, min_volume: float) -> list[dict]:
        """Uitgekomen markten, per einddag opgevraagd: over een langere periode geeft Polymarket een 500."""
        days = [after + timedelta(days=i) for i in range((today - after).days)]
        with ThreadPoolExecutor(WORKERS) as pool:
            pages = list(pool.map(lambda d: self._closed_on(d, after, min_volume), days))
        return list({m["id"]: m for page in pages for m in page}.values())

    def price_before(self, market: dict, as_of: date) -> float | None:
        """Laatste JA-prijs vóór `as_of` 00:00 UTC, of None zonder prijs in de drie dagen ervoor."""
        tokens = _json_list(market.get("clobTokenIds"))
        if not tokens:
            return None
        end = int(datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc).timestamp())
        # Halfuurdata bewaart Polymarket minstens 90 dagen, 3-uursdata altijd.
        for bucket in (1800, 10800):
            params = {"token_id": tokens[0], "start": end - 3 * 86400, "end": end, "bucket_seconds": bucket}
            data = self._get(DATA_URL, "/v2/prices-history", {**params, "page_size": 500}).get("data") or []
            points = [(p["timestamp"], float(p["price"])) for p in data if p["timestamp"] < end]
            if points:
                return max(points)[1]
        return None

    def questions(
        self,
        after: str,
        limit: int = 10,
        skip_ids: set[int] | None = None,
        min_days: int = 3,
        max_days: int = 45,
        min_volume: float = 10_000,
        price_range: tuple[float, float] = (0.02, 0.98),
        today: date | None = None,
    ) -> list[dict]:
        """Uitgekomen ja/nee-vragen zonder uitkomst of prijs.

        Ook vragen waar de markt al vrij zeker was doen mee, zoals in een echt toernooi. Alleen
        met twijfelgevallen zou voorspellen dicht bij 50% vanzelf goed scoren. Buiten 2-98%
        vallen vragen af: verder gaat de bot zelf ook niet."""
        today = today or datetime.now(timezone.utc).date()
        first = date.fromisoformat(after)
        markets = sorted(self._closed_markets(first, today, min_volume), key=_order)
        out: list[dict] = []
        events: set[str] = set()
        # Ook events van al gelogde vragen zijn bezet.
        for m in markets:
            if int(m["id"]) in (skip_ids or set()):
                events.add(_event_key(m))
        for m in markets:
            if len(out) >= limit:
                break
            if _event_key(m) in events or not is_suitable(m, first, today, min_days, max_days):
                continue
            if resolution_of(m) not in ("yes", "no"):
                continue
            as_of = as_of_date(m)
            price = self.price_before(m, as_of)
            if price is None or not price_range[0] <= price <= price_range[1]:
                continue
            events.add(_event_key(m))
            out.append(
                {
                    "post_id": int(m["id"]),
                    "source": self.name,
                    "type": "binary",
                    "title": m["question"],
                    "resolution_criteria": m["description"],
                    "as_of": as_of.isoformat(),
                    "scheduled_close": _day(m["endDate"]).isoformat(),
                }
            )
        return out

    def outcome(self, market_id: int, as_of: str) -> dict:
        """Uitkomst en marktprijs op de peildatum (None als de markt toen te nieuw was). Alleen voor het scoren."""
        market = self._get(GAMMA_URL, f"/markets/{market_id}")
        day, settled = date.fromisoformat(as_of), as_of_date(market)
        usable = settled is not None and day >= settled
        return {
            "resolution": resolution_of(market),
            "market_price": self.price_before(market, day) if usable else None,
        }
