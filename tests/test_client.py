import pytest

from metac import forecast
from metac.client import AuthError, MetaculusClient, MetaculusError, NotAllowedError
from metac.validation import ValidationError

from conftest import NUMERIC_FIELDS, make_post

COMMENT = "This forecast rests on a base rate and recent news. " * 6


def client(fake, **kw):
    return MetaculusClient(transport=fake, retry_wait=0, **kw)


# ---------- authenticatie ----------


def test_token_header_when_env_set(fake, monkeypatch):
    monkeypatch.setenv("METACULUS_TOKEN", "abc")
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot", "is_bot": True})
    assert client(fake).me()["username"] == "bot"
    assert fake.calls[0]["headers"]["Authorization"] == "Token abc"


def test_no_header_without_token_so_proxy_can_inject(fake, monkeypatch):
    monkeypatch.delenv("METACULUS_TOKEN", raising=False)
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot"})
    client(fake).me()
    assert "Authorization" not in fake.calls[0]["headers"]


def test_403_becomes_auth_error_without_leaking_token(fake, monkeypatch):
    monkeypatch.setenv("METACULUS_TOKEN", "geheim123")
    fake.add("GET", "/users/me/", {"detail": "only available to authenticated users"}, status=403)
    with pytest.raises(AuthError) as exc:
        client(fake).me()
    assert "geheim123" not in str(exc.value)


def test_retries_on_429(fake):
    fake.add("GET", "/users/me/", {"detail": "slow down"}, status=429)
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot"})
    assert client(fake).me()["id"] == 1
    assert len(fake.calls) == 2


# ---------- open vragen ----------


def test_open_questions_filters_and_pages(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    done = make_post(102, 202, my_forecasts={"latest": {"end_time": None, "forecast_values": [0.6, 0.4]}})
    group = {"id": 103, "group_of_questions": {"questions": []}, "projects": {}}
    fake.add("GET", "/posts/", {"results": [make_post(101, 201), done, group], "next": "page2"})
    fake.add("GET", "/posts/", {"results": [make_post(104, 204, qtype="numeric", **NUMERIC_FIELDS)], "next": None})

    result = client(fake).open_questions()

    assert [q["post_id"] for q in result] == [101, 104]
    assert result[1]["type"] == "numeric"
    q = fake.calls[1]["query"]
    assert "tournaments=bot-testing-area" in q and "statuses=open" in q
    assert "not_forecaster_id=7" in q  # Metaculus filtert eigen voorspellingen weg
    assert "offset=100" in fake.calls[2]["query"]


def test_open_questions_stops_on_empty_page_despite_next(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    # Metaculus zet `next` ook als er geen resultaten meer zijn.
    fake.add("GET", "/posts/", {"results": [make_post(101, 201)], "next": "page2"})
    fake.add("GET", "/posts/", {"results": [], "next": "page3"})
    result = client(fake).open_questions()
    assert [q["post_id"] for q in result] == [101]
    assert len(fake.calls) == 3  # users/me plus twee pagina's


def test_open_questions_uses_env_tournaments(fake, monkeypatch):
    monkeypatch.setenv("MC_TOURNAMENTS", "minibench, 33121")
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    fake.add("GET", "/posts/", {"results": [], "next": None})
    client(fake).open_questions()
    q = fake.calls[1]["query"]
    assert "tournaments=minibench" in q and "tournaments=33121" in q


def test_all_skips_forecaster_filter(fake):
    fake.add("GET", "/posts/", {"results": [make_post(101, 201)], "next": None})
    client(fake).open_questions(include_forecasted=True)
    assert [c["path"] for c in fake.calls] == ["/posts/"]
    assert "not_forecaster_id" not in fake.calls[0]["query"]


def test_withdrawn_forecast_counts_as_open(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    withdrawn = make_post(105, 205, my_forecasts={"latest": {"end_time": "2026-12-01T00:00:00Z"}})
    fake.add("GET", "/posts/", {"results": [withdrawn], "next": None})
    assert [q["post_id"] for q in client(fake).open_questions()] == [105]


def test_question_detail_numeric(fake):
    fake.add("GET", "/posts/104/", make_post(104, 204, qtype="numeric", unit="°C", **NUMERIC_FIELDS))
    d = client(fake).question(104)
    assert d["question_id"] == 204
    assert d["scaling"]["open_upper_bound"] is True
    assert "bot-testing-area" in d["tournaments"]


def test_question_rejects_empty_group(fake):
    fake.add("GET", "/posts/103/", {"id": 103, "group_of_questions": {}, "projects": {}})
    with pytest.raises(MetaculusError):
        client(fake).question(103)


# ---------- indienen ----------


def test_submit_binary_sends_forecast_then_private_comment(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201))
    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {"id": 9})

    result = client(fake).submit(101, {"type": "binary", "probability": 0.999}, COMMENT)

    assert result["submitted"] is True
    order = [c["path"] for c in fake.calls if c["method"] == "POST"]
    assert order == ["/questions/forecast/", "/comments/create/"]
    body = fake.posted("/questions/forecast/")[0]["json"]
    assert body == [{"question": 201, "source": "api", "probability_yes": 0.98}]
    comment = fake.posted("/comments/create/")[0]["json"]
    assert comment["on_post"] == 101 and comment["is_private"] and comment["included_forecast"]


def test_submit_refuses_tournament_outside_allowlist(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201, tournament="fall-futureeval-2026"))
    with pytest.raises(NotAllowedError):
        client(fake).submit(101, {"type": "binary", "probability": 0.4}, COMMENT)
    assert not fake.posted("/questions/forecast/")


def test_submit_allowed_by_tournament_id(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201, tournament="minibench"))
    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {})
    client(fake, tournaments=("32506",)).submit(101, {"type": "binary", "probability": 0.4}, COMMENT)
    assert fake.posted("/questions/forecast/")


def test_submit_rejects_short_comment_before_any_request(fake):
    with pytest.raises(ValidationError):
        client(fake).submit(101, {"type": "binary", "probability": 0.4}, "too short")
    assert fake.calls == []


def test_submit_rejects_closed_question(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201, status="closed"))
    with pytest.raises(MetaculusError):
        client(fake).submit(101, {"type": "binary", "probability": 0.4}, COMMENT)
    assert not fake.posted("/questions/forecast/")


def test_submit_type_mismatch(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201))
    with pytest.raises(ValidationError):
        client(fake).submit(101, {"type": "percentiles", "values": [1, 2, 3, 4, 5]}, COMMENT)


def test_submit_preview_sends_nothing(fake):
    fake.add("GET", "/posts/104/", make_post(104, 204, qtype="numeric", **NUMERIC_FIELDS))
    result = client(fake).submit(104, {"type": "percentiles", "values": [10, 20, 30, 40, 60]}, COMMENT, dry_run=True)
    assert result["dry_run"] is True
    assert "201 punten" in result["forecast"]["continuous_cdf"]
    assert [c["method"] for c in fake.calls] == ["GET"]


def test_submit_numeric_sends_valid_cdf(fake):
    fake.add("GET", "/posts/104/", make_post(104, 204, qtype="numeric", **NUMERIC_FIELDS))
    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {})
    client(fake).submit(104, {"type": "percentiles", "values": [10, 20, 30, 40, 60]}, COMMENT)
    cdf = fake.posted("/questions/forecast/")[0]["json"][0]["continuous_cdf"]
    assert len(cdf) == 201 and cdf[0] == 0.0 and cdf[-1] < 1.0


def test_submit_multiple_choice_requires_exact_options(fake):
    post = make_post(106, 206, qtype="multiple_choice", options=["A", "B", "C"])
    fake.add("GET", "/posts/106/", post)
    with pytest.raises(ValidationError):
        client(fake).submit(106, {"type": "options", "probabilities": {"A": 0.5, "B": 0.5}}, COMMENT)

    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {})
    client(fake).submit(106, {"type": "options", "probabilities": {"A": 0.7, "B": 0.3, "C": 0.0}}, COMMENT)
    sent = fake.posted("/questions/forecast/")[0]["json"][0]["probability_yes_per_category"]
    assert sent["C"] >= 0.0099 and abs(sum(sent.values()) - 1) < 1e-9


def test_comment_failure_is_reported_clearly(fake):
    fake.add("GET", "/posts/101/", make_post(101, 201))
    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {"detail": "boom"}, status=400)
    with pytest.raises(MetaculusError, match="opmerking niet"):
        client(fake).submit(101, {"type": "binary", "probability": 0.4}, COMMENT)


def test_discrete_uses_inbound_outcome_count(fake):
    fields = {
        "scaling": {"range_min": -0.5, "range_max": 10.5, "zero_point": None, "inbound_outcome_count": 11},
        "open_lower_bound": False,
        "open_upper_bound": False,
    }
    fake.add("GET", "/posts/107/", make_post(107, 207, qtype="discrete", **fields))
    fake.add("POST", "/questions/forecast/", b"")
    fake.add("POST", "/comments/create/", {})
    client(fake).submit(107, {"type": "percentiles", "values": [1, 3, 4, 6, 9]}, COMMENT)
    cdf = fake.posted("/questions/forecast/")[0]["json"][0]["continuous_cdf"]
    assert len(cdf) == 12
    forecast.check_cdf(cdf, forecast.Scaling(-0.5, 10.5, None, False, False, 12))


# ---------- uitgekomen vragen ----------


def test_my_results_reads_scores_per_question(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    listed = make_post(101, 201, status="resolved", actual_resolve_time="2026-12-20T00:00:00Z")
    group = {"id": 103, "group_of_questions": {"questions": []}, "projects": {}}
    fake.add("GET", "/posts/", {"results": [listed, group], "next": None})
    detail = make_post(
        101,
        201,
        status="resolved",
        resolution="yes",
        actual_resolve_time="2026-12-20T00:00:00Z",
        my_forecasts={
            "latest": {"forecast_values": [0.3, 0.7], "end_time": None},
            "score_data": {"baseline_score": 48.5, "peer_score": 3.2, "coverage": 1.0, "note": "x"},
        },
    )
    fake.add("GET", "/posts/101/", detail)

    rows = client(fake).my_results(pause=0)

    assert len(rows) == 1
    row = rows[0]
    assert row["resolution"] == "yes"
    assert row["my_forecast"] == {"probability_yes": 0.7}
    assert row["scores"] == {"baseline_score": 48.5, "peer_score": 3.2, "coverage": 1.0}
    q = fake.calls[1]["query"]
    assert "forecaster_id=7" in q and "statuses=resolved" in q


def test_my_results_since_skips_older_without_detail_request(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    old = make_post(101, 201, status="resolved", actual_resolve_time="2026-11-01T00:00:00Z")
    fake.add("GET", "/posts/", {"results": [old], "next": None})
    assert client(fake).my_results(since="2026-12-01", pause=0) == []
    assert not [c for c in fake.calls if c["path"] == "/posts/101/"]


def test_staff_comments_asks_only_staff_and_drops_deleted(fake):
    fake.add(
        "GET",
        "/comments/",
        {
            "results": [
                {"created_at": "2026-12-01T10:00:00Z", "author": {"username": "mod"}, "text": "Miller counts."},
                {"created_at": "2026-11-01T10:00:00Z", "author": {"username": "mod"}, "text": "x", "is_soft_deleted": True},
            ]
        },
    )
    rows = client(fake).staff_comments(43321)
    assert rows == [{"date": "2026-12-01", "author": "mod", "text": "Miller counts."}]
    q = fake.calls[0]["query"]
    assert "author_is_staff=true" in q and "post=43321" in q


def test_backtest_questions_hide_outcome_and_respect_cutoff(fake):
    new = make_post(201, 301, status="resolved", resolution="yes", open_time="2026-10-05T12:00:00Z",
                    actual_close_time="2026-10-20T00:00:00Z")
    old = make_post(202, 302, status="resolved", resolution="no", open_time="2026-03-01T00:00:00Z")
    group = {"id": 203, "group_of_questions": {"questions": []}, "projects": {}}
    fake.add("GET", "/posts/", {"results": [new, old, group]})
    rows = client(fake).backtest_questions("fall-futureeval-2026", after="2026-07-01")
    assert rows == [{"post_id": 201, "title": "Test question 201?", "type": "binary",
                     "as_of": "2026-10-05", "closed": "2026-10-20"}]
    assert "statuses=resolved" in fake.calls[0]["query"]


# ---------- groepsvragen ----------


def make_group(post_id=301, subs=(("2027", "open"), ("2028", "open"), ("2026", "resolved")), qtype="binary"):
    questions = [
        {"id": 400 + i, "label": label, "type": qtype, "status": status, "title": f"Q {label}",
         "scheduled_close_time": f"{label}-12-31T00:00:00Z", "my_forecasts": {"latest": None},
         **(NUMERIC_FIELDS if qtype == "numeric" else {})}
        for i, (label, status) in enumerate(subs)
    ]
    return {
        "id": post_id,
        "title": "Group question?",
        "projects": {"tournament": [{"id": 32506, "slug": "bot-testing-area"}]},
        "group_of_questions": {"description": "D", "resolution_criteria": "R", "fine_print": "", "questions": questions},
    }


def test_open_and_show_include_groups(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    fake.add("GET", "/posts/", {"results": [make_group()], "next": None})
    rows = client(fake).open_questions()
    assert rows[0]["type"] == "group" and rows[0]["subquestions"] == 2
    fake.add("GET", "/posts/301/", make_group())
    d = client(fake).question(301)
    assert [s["label"] for s in d["subquestions"]] == ["2027", "2028", "2026"]
    assert d["resolution_criteria"] == "R"


def test_group_submit_sends_one_body_per_open_subquestion(fake):
    fake.add("GET", "/posts/301/", make_group())
    fake.add("POST", "/questions/forecast/", {})
    fake.add("POST", "/comments/create/", {})
    payload = forecast.build_group_payload({"2027": {"binary": 0.3}, "2028": {"binary": 0.99}})
    client(fake).submit(301, payload, COMMENT)
    bodies = fake.posted("/questions/forecast/")[0]["json"]
    assert {b["question"]: b["probability_yes"] for b in bodies} == {400: 0.3, 401: 0.98}
    assert len(fake.posted("/comments/create/")) == 1


def test_group_submit_requires_every_open_subquestion_and_nothing_else(fake):
    fake.add("GET", "/posts/301/", make_group())
    with pytest.raises(ValidationError):
        client(fake).submit(301, forecast.build_group_payload({"2027": {"binary": 0.3}}), COMMENT)
    with pytest.raises(ValidationError):
        client(fake).submit(
            301, forecast.build_group_payload({"2027": {"binary": 0.3}, "2028": {"binary": 0.3}, "2026": {"binary": 0.3}}), COMMENT
        )
    with pytest.raises(ValidationError):
        client(fake).submit(301, forecast.build_payload(binary=0.3), COMMENT)
    assert fake.posted("/questions/forecast/") == []


def test_group_numeric_subquestions_get_cdfs(fake):
    fake.add("GET", "/posts/302/", make_group(302, subs=(("A", "open"),), qtype="numeric"))
    payload = forecast.build_group_payload({"A": {"percentiles": [10, 20, 30, 40, 50]}})
    out = client(fake).submit(302, payload, COMMENT, dry_run=True)
    assert out["subquestions"] == 1 and "201 punten" in out["forecast"][0]["continuous_cdf"]


def test_resolution_of_subquestion(fake):
    g = make_group()
    g["group_of_questions"]["questions"][2]["resolution"] = "yes"
    fake.add("GET", "/posts/301/", g)
    info = client(fake).resolution(301, sub="2026")
    assert info["status"] == "resolved" and info["resolution"] == "yes"


# ---------- rate limit ----------


def test_429_waits_long_enough_for_cloudflare(fake):
    """Cloudflare-fout 1015 duurt zo'n minuut; 2 en 4 s wachten (de oude regel) liet de opmerking falen."""
    waits = []
    fake.add("GET", "/users/me/", {"error_code": 1015, "retryable": True}, status=429)
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot"})
    c = MetaculusClient(transport=fake, retry_wait=2.0, sleep=waits.append)
    assert c.me()["username"] == "bot"
    assert waits == [30.0]


def test_429_follows_retry_after_hint_but_caps_it(fake):
    waits = []
    fake.add("GET", "/users/me/", {"retry_after": 45}, status=429)
    fake.add("GET", "/users/me/", {"retry_after": 999}, status=429)
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot"})
    c = MetaculusClient(transport=fake, retry_wait=0, sleep=waits.append)
    c.me()
    assert waits == [45.0, 120.0]


def test_5xx_keeps_short_backoff(fake):
    waits = []
    fake.add("GET", "/users/me/", b"oops", status=502)
    fake.add("GET", "/users/me/", {"id": 1, "username": "bot"})
    MetaculusClient(transport=fake, retry_wait=2.0, sleep=waits.append).me()
    assert waits == [2.0]


# ---------- dekking ----------


def _timed(post_id, opened, closes):
    post = make_post(post_id, post_id + 100)
    post["open_time"] = opened
    post["scheduled_close_time"] = closes
    return post


def test_coverage_counts_opened_and_forecast_per_day(fake):
    posts = [
        _timed(3, "2026-12-16T20:00:00Z", "2026-12-16T23:00:00Z"),
        _timed(2, "2026-12-15T10:00:00Z", "2026-12-15T13:00:00Z"),
        _timed(1, "2026-12-15T08:00:00Z", "2026-12-15T11:00:00Z"),
        _timed(0, "2026-12-10T08:00:00Z", "2026-12-10T11:00:00Z"),  # te oud: stopt het bladeren
    ]
    fake.add("GET", "/posts/", {"results": posts, "next": None})
    fake.add("GET", "/posts/", {"results": [posts[1], posts[3]], "next": None})
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    out = client(fake).coverage("minibench", "2026-12-14")
    assert (out["opened"], out["forecast"], out["missed"]) == (3, 1, 2)
    assert out["coverage"] == pytest.approx(0.333, abs=1e-3)
    assert out["per_day"] == {"2026-12-15": {"opened": 2, "forecast": 1}, "2026-12-16": {"opened": 1, "forecast": 0}}
    assert out["median_window_hours"] == 3.0
    assert out["last_opened"] == "2026-12-16T20:00:00Z"
    queries = [c["query"] for c in fake.calls if c["path"] == "/posts/"]
    assert "order_by=-open_time" in queries[0] and "statuses=closed" in queries[0]
    assert "forecaster_id=7" in queries[1]


def test_coverage_without_questions(fake):
    fake.add("GET", "/posts/", {"results": [], "next": None})
    fake.add("GET", "/users/me/", {"id": 7})
    out = client(fake).coverage("minibench", "2026-12-14")
    assert out["opened"] == 0 and out["coverage"] is None and out["median_window_hours"] is None


def test_closing_within_filters_on_hours():
    from datetime import datetime, timezone

    from metac.client import closing_within

    now = datetime(2026, 12, 19, 12, tzinfo=timezone.utc)
    items = [
        {"post_id": 1, "scheduled_close_time": "2026-12-19T14:00:00Z"},
        {"post_id": 2, "scheduled_close_time": "2026-12-25T00:00:00Z"},
        {"post_id": 3, "scheduled_close_time": None},
    ]
    assert [i["post_id"] for i in closing_within(items, 3, now=now)] == [1]


# ---------- vraagtekst ----------


def test_clean_text_strips_markup_noise():
    from metac.client import clean_text

    raw = "[<u>Forbes</u>](https://x.org) said \\$2.6 billion&nbsp;in&#x20;\n\n\n\nfour   \nlines"
    assert clean_text(raw) == "[Forbes](https://x.org) said $2.6 billion in\n\nfour\nlines"
    assert clean_text(None) is None


def test_question_detail_flags_hidden_fields():
    from metac.client import question_detail

    post = make_post(5, 6, description=None, resolution_criteria=None, fine_print=None)
    detail = question_detail(post)
    assert detail["hidden_fields"] == ["description", "resolution_criteria"]
    assert "hidden_fields" not in question_detail(make_post(5, 6))


def test_lost_connection_is_retried_for_reads_and_forecasts_but_not_comments():
    from metac.client import NO_CONNECTION, MetaculusClient

    calls = []

    def broken(method, url, headers, body):
        calls.append(url)
        return NO_CONNECTION, b"timed out"

    c = MetaculusClient(token="t", transport=broken, sleep=lambda _s: None)
    for method, path, tries in (("GET", "users/me/", 3), ("POST", "questions/forecast/", 3), ("POST", "comments/create/", 1)):
        calls.clear()
        with pytest.raises(MetaculusError, match="geen verbinding"):
            c._request(method, path)
        assert len(calls) == tries, path


def test_coverage_ignores_announcements(fake):
    notebook = {"id": 9, "open_time": "2026-12-16T21:00:00Z", "notebook": {}}
    fake.add("GET", "/posts/", {"results": [notebook, _timed(3, "2026-12-16T20:00:00Z", "2026-12-16T23:00:00Z")], "next": None})
    fake.add("GET", "/posts/", {"results": [], "next": None})
    fake.add("GET", "/users/me/", {"id": 7})
    assert client(fake).coverage("minibench", "2026-12-14")["opened"] == 1


def test_question_shows_number_of_forecasters(fake):
    post = make_post()
    post["nr_forecasters"] = 299
    fake.add("GET", "/posts/101/", post)
    assert client(fake).question(101)["forecasters"] == 299
