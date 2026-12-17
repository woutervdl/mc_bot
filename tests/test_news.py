import json
import urllib.parse

import pytest

from metac import news
from metac.cli import main
from metac.news import Article, NewsError, NewsSource
from metac.news.gdelt import GdeltSource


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


def test_gdelt_retries_once_on_rate_limit():
    slept = []
    fake = FakeGdelt(
        (200, b"Please limit requests to one every 5 seconds."),
        (200, {"articles": [gdelt_item("After wait")]}),
    )
    clock = iter([0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    src = GdeltSource(transport=fake, sleep=slept.append, clock=lambda: next(clock))
    arts = src.search("anything")
    assert [a.title for a in arts] == ["After wait"]
    assert len(fake.urls) == 2
    assert slept == [5.0]


def test_gdelt_gives_up_after_second_rate_limit():
    fake = FakeGdelt((429, b"slow down"))
    with pytest.raises(NewsError, match="rate limit"):
        source(fake).search("anything")


@pytest.mark.parametrize("kw", [{"query": " "}, {"query": "x", "days": 0}, {"query": "x", "limit": 999}])
def test_shared_argument_checks(kw):
    with pytest.raises(NewsError):
        source(FakeGdelt((200, {}))).search(**kw)


def test_registry_default_and_env(monkeypatch):
    assert news.get_source().name == "gdelt"
    monkeypatch.setenv("MC_NEWS_SOURCE", "nope")
    with pytest.raises(NewsError, match="Beschikbaar: gdelt"):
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
