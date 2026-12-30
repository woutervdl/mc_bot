"""Backtestvragen van Polymarket: selectie, lekken en scoren. Geen netwerk."""

import json
import urllib.parse
from datetime import date, datetime, timezone

import pytest

from metac import journal, markets
from metac.cli import main
from metac.validation import ValidationError

TODAY = date(2026, 12, 30)


def market(mid=1, event=None, yes="0", **over):
    m = {
        "id": str(mid),
        "question": f"Will thing {mid} happen by December 1?",
        "description": "Resolves Yes if thing happens.",
        "outcomes": '["Yes", "No"]',
        "outcomePrices": json.dumps([yes, str(1 - float(yes))]),
        "clobTokenIds": json.dumps([f"tok{mid}", f"no{mid}"]),
        "startDate": "2026-11-10T15:00:00Z",
        "endDate": "2026-12-01T00:00:00Z",
        "closed": True,
        "umaResolutionStatus": "resolved",
        "events": [{"id": str(event or mid)}],
        "tags": [{"slug": "politics"}],
    }
    m.update(over)
    return m


class FakePolymarket:
    def __init__(self, rows, prices=None):
        self.rows, self.prices, self.urls = rows, prices or {}, []

    def __call__(self, url, headers):
        self.urls.append(url)
        parts = urllib.parse.urlparse(url)
        q = urllib.parse.parse_qs(parts.query)
        if parts.path == "/markets/keyset":
            i = int(q.get("after_cursor", ["0"])[0])
            rows = [m for m in self.rows if q["end_date_min"][0] <= m["endDate"] <= q["end_date_max"][0]]
            body = {"markets": rows[i : i + 1]}
            if i + 1 < len(rows):
                body["next_cursor"] = str(i + 1)
        elif parts.path == "/v2/prices-history":
            end = int(q["end"][0])
            p = self.prices.get(q["token_id"][0], 0.4)
            # Het laatste punt ligt op de grens zelf en hoort niet mee te tellen.
            body = {"data": [{"timestamp": t, "price": x} for t, x in ((end - 7200, 0.2), (end - 60, p), (end, 0.99))]}
        else:
            body = next(m for m in self.rows if parts.path == f"/markets/{m['id']}")
        return 200, json.dumps(body).encode()


def ask(rows, prices=None, **kw):
    fake = FakePolymarket(rows, prices)
    return markets.PolymarketClient(fake).questions("2026-11-01", today=TODAY, **kw), fake


def test_questions_hide_outcome_and_price():
    rows, _ = ask([market(1, yes="1")])
    assert set(rows[0]) == {
        "post_id", "source", "type", "title", "resolution_criteria", "as_of", "scheduled_close"
    }
    assert rows[0]["as_of"] == "2026-11-13"


@pytest.mark.parametrize(
    "over",
    [
        {"startDate": "2026-10-20T00:00:00Z"},  # vóór de kennisgrens
        {"endDate": "2027-01-05T00:00:00Z"},  # vroeg op JA uitgekomen
        {"endDate": "2026-11-15T00:00:00Z"},  # te korte looptijd
        {"outcomes": '["Up", "Down"]'},
        {"tags": [{"slug": "sports"}]},
        {"outcomePrices": '["0.5", "0.5"]'},
        {"umaResolutionStatus": "proposed"},
        {"question": "Bitcoin Up or Down on November 12?"},
    ],
)
def test_unsuitable_markets_are_dropped(over):
    assert ask([market(1, **over)])[0] == []


def test_one_question_per_event_and_logged_events_are_skipped():
    rows = [market(1, event=7), market(2, event=7), market(3, event=8), market(4, event=8)]
    assert len(ask(rows)[0]) == 2
    picked = ask(rows, skip_ids={1})[0]
    assert len(picked) == 1 and picked[0]["post_id"] in (3, 4)


def test_near_certain_prices_are_dropped():
    rows, _ = ask([market(1), market(2), market(3)], {"tok1": 0.01, "tok2": 0.99})
    assert [r["post_id"] for r in rows] == [3]


def test_price_is_last_before_as_of():
    fake = FakePolymarket([market(1)], {"tok1": 0.31})
    out = markets.PolymarketClient(fake).outcome(1, "2026-11-13")
    assert out == {"resolution": "no", "market_price": 0.31}
    end = int(datetime(2026, 11, 13, tzinfo=timezone.utc).timestamp())
    assert f"&end={end}&" in fake.urls[-1]


def test_opening_price_is_not_used_as_benchmark():
    out = markets.PolymarketClient(FakePolymarket([market(1)])).outcome(1, "2026-11-12")
    assert out == {"resolution": "no", "market_price": None}


def test_too_many_pages_is_an_error(monkeypatch):
    monkeypatch.setattr(markets, "MAX_PAGES", 1)
    with pytest.raises(markets.MarketError):
        ask([market(1), market(2)])


def test_http_error_is_reported():
    with pytest.raises(markets.MarketError, match="403"):
        markets.PolymarketClient(lambda u, h: (403, b"nope")).outcome(1, "2026-11-13")


def record(mid, variant, p):
    return {
        "post_id": mid, "source": "polymarket", "type": "binary", "variant": variant, "as_of": "2026-11-13",
        "leak": False, "estimates": {"a": p}, "final": p,
    }


def test_score_puts_market_price_beside_variants(tmp_path, monkeypatch, capsys):
    from metac.news import http

    monkeypatch.setattr(http, "urllib_transport", FakePolymarket([market(1), market(2, yes="1")]))
    path = tmp_path / "b.jsonl"
    for r in (record(1, "v1", 0.1), record(1, "v2", 0.4), record(2, "v1", 0.9)):
        journal.append(r, path)
    args = ["score", "--journal", str(path), "--pause", "0"]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["questions"] == 3
    assert main([*args, "--variant", "v1"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["versus_market"]["questions"] == 2
    assert out["versus_market"]["final_minus_market"] > 0
    assert out["summary"]["best_count"] == {"a": 2}


def test_market_record_needs_as_of_and_known_source():
    r = record(1, "v1", 0.1)
    with pytest.raises(ValidationError):
        journal.check_record({**r, "source": "onbekend"})
    del r["as_of"]
    with pytest.raises(ValidationError):
        journal.check_record(r)


def test_news_never_passes_as_of(monkeypatch, capsys):
    from metac import news

    seen = []

    class Source:
        name = "nep"

        def search(self, query, days, limit, before=None):
            seen.append(before)
            return []

    monkeypatch.setattr(news, "get_source", lambda _name: Source())
    monkeypatch.setenv("MC_AS_OF", "2026-11-13")
    for extra in ([], ["--before", "2026-12-01"], ["--before", "2026-11-05"]):
        assert main(["news", "x", *extra]) == 0
    assert seen == ["2026-11-13", "2026-11-13", "2026-11-05"]


def test_tempering_is_reported_per_certainty_group():
    assert journal.temper(0.5) == pytest.approx(0.5)
    assert 0.05 < journal.temper(0.05) < 0.5 < journal.temper(0.95) < 0.95
    rows = [
        {"final": 0.1, "market_price": 0.4, "resolution": "yes"},
        {"final": 0.05, "market_price": 0.04, "resolution": "no"},
        {"final": 0.05, "market_price": None, "resolution": "no"},
    ]
    out = journal.tempering_report(rows)
    assert (out["alles"]["questions"], out["twijfel"]["questions"], out["rest"]["questions"]) == (2, 1, 1)
    assert out["twijfel"]["tempered_minus_final"] > 0 > out["rest"]["tempered_minus_final"]
