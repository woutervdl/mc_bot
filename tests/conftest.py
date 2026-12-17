"""Gedeelde testhulpen: een nep-Metaculus zonder netwerk."""

import json

import pytest

from metac import client as client_mod
from metac.news import gdelt as gdelt_mod


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Geen enkele test mag het echte Metaculus bereiken."""

    def refuse(*_args, **_kwargs):
        raise AssertionError("Test probeerde een echte netwerkaanroep te doen.")

    monkeypatch.setattr(client_mod, "_urllib_transport", refuse)
    monkeypatch.setattr(gdelt_mod, "_urllib_transport", refuse)
    monkeypatch.delenv("MC_NEWS_SOURCE", raising=False)
    monkeypatch.delenv("MC_TOURNAMENTS", raising=False)
    monkeypatch.delenv("METACULUS_API_BASE_URL", raising=False)


class FakeMetaculus:
    """Neemt verzoeken op en geeft vooraf ingestelde antwoorden terug."""

    def __init__(self):
        self.routes = {}
        self.calls = []

    def add(self, method, path, body, status=200):
        self.routes.setdefault((method, path), []).append((status, body))

    def __call__(self, method, url, headers, data):
        path = url.split("/api", 1)[1].split("?", 1)[0]
        query = url.split("?", 1)[1] if "?" in url else ""
        self.calls.append(
            {
                "method": method,
                "path": path,
                "query": query,
                "headers": headers,
                "json": json.loads(data) if data else None,
            }
        )
        responses = self.routes.get((method, path))
        if not responses:
            return 404, b'{"detail": "Not found."}'
        status, body = responses[0] if len(responses) == 1 else responses.pop(0)
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return status, raw

    def posted(self, path):
        return [c for c in self.calls if c["method"] == "POST" and c["path"] == path]


@pytest.fixture
def fake():
    return FakeMetaculus()


def make_post(post_id=101, qid=201, qtype="binary", tournament="bot-testing-area", status="open", **qfields):
    question = {
        "id": qid,
        "title": f"Test question {post_id}?",
        "type": qtype,
        "status": status,
        "description": "Background.",
        "resolution_criteria": "Resolves YES if ...",
        "fine_print": "",
        "scheduled_close_time": "2026-12-31T00:00:00Z",
        "my_forecasts": {"latest": None, "history": []},
    }
    question.update(qfields)
    return {
        "id": post_id,
        "title": question["title"],
        "projects": {
            "tournament": [{"id": 32506, "slug": tournament}],
            "default_project": {"id": 32506, "slug": tournament},
        },
        "question": question,
    }


NUMERIC_FIELDS = {
    "scaling": {"range_min": 0.0, "range_max": 100.0, "zero_point": None},
    "open_lower_bound": False,
    "open_upper_bound": True,
}
