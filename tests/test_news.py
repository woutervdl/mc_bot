import json
import urllib.parse

import pytest

from metac import news
from metac.cli import main
from metac.news import Article, NewsError, NewsSource
from metac.news import gdelt
from metac.news.gdelt import RETRYABLE, GdeltSource

from metac.news import http as news_http
from metac.news.google_news import GoogleNewsSource

# De echte transport, bewaard voordat de no_network-fixture hem vervangt.
REAL_TRANSPORT = news_http.urllib_transport


def gdelt_item(title, url=None, seendate="20261217T083000Z", domain="reuters.com"):
    return {
        "url": url or f"https://{domain}/{abs(hash(title))}",
        "title": title,
        "seendate": seendate,
        "domain": domain,
        "language": "English",
        "sourcecountry": "United States",
    }


class FakeGdelt:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.urls = []

    def __call__(self, url, headers):
        self.urls.append(url)
        status, body = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return status, raw

    def params(self, i=0):
        return dict(urllib.parse.parse_qsl(self.urls[i].split("?", 1)[1]))


def source(fake, **kw):
    kw.setdefault("sleep", lambda s: None)
    return GdeltSource(transport=fake, **kw)


def test_gdelt_maps_and_dedupes():
    fake = FakeGdelt(
        (
            200,
            {
                "articles": [
                    gdelt_item("Fed holds  rates steady"),
                    gdelt_item("Fed holds rates steady", domain="copycat.example"),
                    gdelt_item("ECB cuts", seendate="20261216T120000Z", domain="ft.com"),
                ]
            },
        )
    )
    arts = source(fake).search("Federal Reserve", days=7, limit=10)
    assert [a.title for a in arts] == ["Fed holds rates steady", "ECB cuts"]
    assert arts[0].published == "2026-12-17T08:30:00Z"
    assert arts[0].source == "reuters.com"
    assert arts[0].language == "english"
    p = fake.params()
    assert p["query"] == "Federal Reserve sourcelang:english"
    assert p["timespan"] == "7d" and p["mode"] == "artlist" and p["format"] == "json"


@pytest.mark.parametrize(
    "raw, clean",
    [
        ("Asian stocks rally , central banks loom", "Asian stocks rally, central banks loom"),
        ("BoE imposes 0 . 25 % rise", "BoE imposes 0.25% rise"),
        ("Interest rates LIVE : decision at 12pm", "Interest rates LIVE: decision at 12pm"),
        ("run - up to Christmas", "run - up to Christmas"),
    ],
)
def test_clean_title(raw, clean):
    assert gdelt.clean_title(raw) == clean


def test_gdelt_respects_limit_and_explicit_language():
    fake = FakeGdelt((200, {"articles": [gdelt_item(f"Story {i}") for i in range(20)]}))
    arts = source(fake).search("x sourcelang:dutch", limit=3)
    assert len(arts) == 3
    assert fake.params()["query"] == "x sourcelang:dutch"


def test_gdelt_empty_body_means_no_results():
    assert source(FakeGdelt((200, b""))).search("nothing here") == []


def test_gdelt_plain_text_error_is_reported():
    fake = FakeGdelt((200, b"The specified phrase is too short."))
    with pytest.raises(NewsError, match="too short"):
        source(fake).search("ab")


def test_gdelt_retries_with_growing_waits():
    slept = []
    fake = FakeGdelt(
        (200, b"Please limit requests to one every 5 seconds."),
        (429, b"Too Many Requests"),
        (RETRYABLE, b"Connection reset by peer"),
        (200, {"articles": [gdelt_item("After wait")]}),
    )
    # Klok staat stil op een groot getal: het interval is dan al ruim voorbij,
    # zodat alleen de herpoging-wachttijden in `slept` komen.
    src = GdeltSource(transport=fake, sleep=slept.append, clock=lambda: 1000.0, min_interval=0)
    arts = src.search("anything")
    assert [a.title for a in arts] == ["After wait"]
    assert len(fake.urls) == 4
    assert slept == [5.0, 10.0, 20.0]


def test_gdelt_spaces_consecutive_requests():
    slept = []
    fake = FakeGdelt((200, {"articles": []}))
    src = GdeltSource(transport=fake, sleep=slept.append, clock=lambda: 0.0)
    src.search("one")
    src.search("two")
    assert slept == [5.0]


def test_gdelt_gives_up_after_all_retries():
    fake = FakeGdelt((429, b"slow down"))
    with pytest.raises(NewsError, match="4 pogingen"):
        source(fake).search("anything")
    assert len(fake.urls) == 4


@pytest.mark.parametrize("kw", [{"query": " "}, {"query": "x", "days": 0}, {"query": "x", "limit": 999}])
def test_shared_argument_checks(kw):
    with pytest.raises(NewsError):
        source(FakeGdelt((200, {}))).search(**kw)


def test_registry_default_and_env(monkeypatch):
    assert news.get_source().name == "google"
    monkeypatch.setenv("MC_NEWS_SOURCE", "GDELT")
    assert news.get_source().name == "gdelt"
    monkeypatch.setenv("MC_NEWS_SOURCE", "nope")
    with pytest.raises(NewsError, match="Beschikbaar: gdelt, google"):
        news.get_source()


class StubSource:
    """Zo weinig is nodig voor een nieuwe bron."""

    name = "stub"

    def search(self, query, days=30, limit=10):
        return [Article(title=f"About {query}", url="https://example.org/a", published="", source="example.org")]


def test_a_new_source_plugs_in_without_other_changes(monkeypatch, capsys):
    assert isinstance(StubSource(), NewsSource)
    monkeypatch.setitem(news.SOURCES, "stub", StubSource)
    monkeypatch.setenv("MC_NEWS_SOURCE", "stub")
    assert main(["news", "tariffs"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["source"] == "stub"
    assert out["articles"][0]["title"] == "About tariffs"


def test_cli_reports_news_errors(capsys):
    assert main(["news", "x", "--source", "nope"]) == 1
    assert "Onbekende nieuwsbron" in capsys.readouterr().err


def test_transport_turns_connection_reset_into_retryable(monkeypatch):
    import urllib.error

    def reset(*_a, **_k):
        raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))

    monkeypatch.setattr(news_http.urllib.request, "urlopen", reset)
    status, body = REAL_TRANSPORT("https://example.invalid", {})
    assert status == RETRYABLE
    assert b"reset" in body


# ---------- Google News RSS ----------


def rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link><pubDate>{d}</pubDate>"
        f'<source url="{su}">{s}</source></item>'
        for t, link, d, s, su in items
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'.encode()


def gn(fake, **kw):
    kw.setdefault("sleep", lambda s: None)
    return GoogleNewsSource(transport=fake, **kw)


def test_google_maps_sorts_and_strips_outlet():
    fake = FakeGdelt(
        (
            200,
            rss(
                ("Older story - Bank of England", "https://news.google.com/a", "Tue, 15 Dec 2026 11:57:50 GMT",
                 "Bank of England", "https://www.bankofengland.co.uk"),
                ("BoE holds rates - Reuters", "https://news.google.com/b", "Thu, 17 Dec 2026 12:29:08 GMT",
                 "Reuters", "https://www.reuters.com"),
                ("BoE holds rates - Reuters", "https://news.google.com/c", "Thu, 17 Dec 2026 12:00:00 GMT",
                 "Reuters", "https://www.reuters.com"),
            ),
        )
    )
    arts = gn(fake).search('"Bank of England"', days=7, limit=10)
    assert [a.title for a in arts] == ["BoE holds rates", "Older story"]
    assert arts[0].published == "2026-12-17T12:29:08Z"
    assert arts[0].source == "reuters.com"
    assert arts[0].language == "en"
    q = dict(urllib.parse.parse_qsl(fake.urls[0].split("?", 1)[1]))
    assert q["q"] == '"Bank of England" when:7d'
    assert q["ceid"] == "US:en"


def test_google_limit():
    items = [(f"S{i} - X", f"https://n/{i}", f"Thu, {10 + i} Dec 2026 10:00:00 GMT", "X", "https://x.com")
             for i in range(5)]
    arts = gn(FakeGdelt((200, rss(*items)))).search("q", limit=2)
    assert [a.title for a in arts] == ["S4", "S3"]


def test_google_retries_then_gives_up():
    slept = []
    fake = FakeGdelt((503, b"busy"))
    with pytest.raises(NewsError, match="3 pogingen"):
        gn(fake, sleep=slept.append).search("q")
    assert slept == [2.0, 5.0]


def test_google_rejects_entity_expansion():
    bomb = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><rss>&b;</rss>'
    with pytest.raises(NewsError, match="geen geldige feed"):
        gn(FakeGdelt((200, bomb))).search("q")


def test_google_bad_xml():
    with pytest.raises(NewsError, match="geen geldige feed"):
        gn(FakeGdelt((200, b"<html>oops"))).search("q")


# ---------- backtests: nieuws tot een peildatum ----------


def test_google_before_uses_date_window_and_drops_later_articles():
    fake = FakeGdelt(
        (
            200,
            rss(
                ("Before - Reuters", "https://news.google.com/a", "Wed, 30 Sep 2026 07:00:00 GMT", "Reuters", "https://www.reuters.com"),
                ("Leak - Reuters", "https://news.google.com/b", "Thu, 01 Oct 2026 07:00:00 GMT", "Reuters", "https://www.reuters.com"),
            ),
        )
    )
    arts = gn(fake).search("Fed", days=14, before="2026-10-01")
    assert [a.title for a in arts] == ["Before"]
    q = fake.params()["q"]
    assert "after:2026-09-17" in q and "before:2026-10-01" in q and "when:" not in q


def test_gdelt_before_uses_start_and_end():
    fake = FakeGdelt((200, {"articles": [gdelt_item("Old", seendate="20260920T080000Z"),
                                         gdelt_item("New", seendate="20261002T080000Z")]}))
    arts = source(fake).search("Fed", days=10, before="2026-10-01")
    assert [a.title for a in arts] == ["Old"]
    p = fake.params()
    assert p["startdatetime"] == "20260921000000" and p["enddatetime"] == "20261001000000"
    assert "timespan" not in p


def test_before_must_be_a_date():
    with pytest.raises(NewsError):
        source(FakeGdelt((200, {}))).search("Fed", before="gisteren")


def test_backdated_sites_are_dropped_only_in_backtests():
    from datetime import date

    from metac.news.base import Article, drop_after

    old = Article("Liberals flip riding", "https://x", "2026-11-01T00:00:00Z", "opendatacanada.ca")
    ok = Article("Byelection called", "https://y", "2026-11-01T00:00:00Z", "cbc.ca")
    assert drop_after([old, ok], date(2026, 11, 6)) == [ok]
    assert drop_after([old, ok], None) == [old, ok]
