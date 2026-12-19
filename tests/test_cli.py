import json

from metac.cli import main


def _comment(tmp_path, words=60):
    f = tmp_path / "c.md"
    f.write_text("reason " * words)
    return str(f)


def test_submit_dry_run_clamps(tmp_path, capsys):
    rc = main(["submit", "1", "--binary", "0.999", "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["payload"]["probability"] == 0.98


def test_submit_rejects_short_comment(tmp_path):
    rc = main(["submit", "1", "--binary", "0.5", "--comment-file", _comment(tmp_path, 3), "--dry-run"])
    assert rc == 1


def test_submit_needs_exactly_one_forecast(tmp_path):
    rc = main(["submit", "1", "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc == 1


def test_real_submit_auth_failure_fails_cleanly(tmp_path, monkeypatch, capsys):
    from metac import client as client_mod

    monkeypatch.delenv("METACULUS_TOKEN", raising=False)
    monkeypatch.setattr(client_mod, "_urllib_transport", lambda *a: (403, b'{"detail": "no auth"}'))
    rc = main(["submit", "1", "--binary", "0.5", "--comment-file", _comment(tmp_path)])
    assert rc == 1
    assert "Token" in capsys.readouterr().err


def test_budget_from_env(monkeypatch, capsys):
    monkeypatch.setenv("MC_MAX_QUESTIONS_PER_RUN", "2")
    assert main(["budget"]) == 0
    assert capsys.readouterr().out.strip() == "2"


def test_submit_accepts_negative_percentiles_without_equals(tmp_path, capsys):
    # Zonder "=" las argparse "-20,..." als een onbekende optie.
    rc = main(
        ["submit", "1", "--percentiles", "-20,-8,-3,1,9", "--comment-file", _comment(tmp_path), "--dry-run"]
    )
    assert rc == 0
    assert capsys.readouterr().out


def test_submit_accepts_dates_as_percentiles(tmp_path, capsys):
    dates = "2027-05-15,2027-09-30,2028-04-30,2029-06-01,2031-01-31"
    rc = main(["submit", "1", "--percentiles", dates, "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["payload"]["values"][0] == 1810339200  # 2027-05-15 00:00 UTC


def test_submit_rejects_bad_date(tmp_path):
    rc = main(["submit", "1", "--percentiles", "2027-13-01,2,3,4,5", "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc != 0


def test_submit_group_file_dry_run(tmp_path, capsys):
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"2027": {"binary": 0.2}, "2028": {"percentiles": ["2027-01-01", "2027-03-01", "2027-06-01", "2027-09-01", "2028-01-01"]}}))
    rc = main(["submit", "1", "--group-file", str(g), "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["payload"]["type"] == "group" and out["payload"]["forecasts"]["2027"]["probability"] == 0.2


def test_submit_group_file_excludes_other_forecasts(tmp_path):
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"2027": {"binary": 0.2}}))
    rc = main(["submit", "1", "--group-file", str(g), "--binary", "0.3", "--comment-file", _comment(tmp_path), "--dry-run"])
    assert rc == 1


def test_coverage_uses_days_and_tournament(monkeypatch, capsys):
    from metac import cli

    seen = {}

    class FakeClient:
        def coverage(self, tournament, since):
            seen.update(tournament=tournament, since=since)
            return {"opened": 0}

    monkeypatch.setattr(cli, "MetaculusClient", FakeClient)
    assert main(["coverage", "--tournament", "minibench", "--since", "2026-12-01"]) == 0
    assert seen == {"tournament": "minibench", "since": "2026-12-01"}
    assert main(["coverage", "--days", "3"]) == 0
    assert seen["tournament"] == "minibench" and len(seen["since"]) == 10


def test_open_closing_within_filters(monkeypatch, capsys):
    from metac import cli

    class FakeClient:
        def open_questions(self, include_forecasted=False):
            return [
                {"post_id": 1, "scheduled_close_time": "2000-01-01T00:00:00Z"},
                {"post_id": 2, "scheduled_close_time": "2999-01-01T00:00:00Z"},
            ]

    monkeypatch.setattr(cli, "MetaculusClient", FakeClient)
    assert main(["open", "--closing-within", "6"]) == 0
    assert [q["post_id"] for q in json.loads(capsys.readouterr().out)] == [1]


def test_watch_prints_plan(monkeypatch, capsys, tmp_path):
    from metac import cli

    class FakeClient:
        def open_questions(self, include_forecasted=False):
            return [{"post_id": 5, "scheduled_close_time": "2000-01-01T00:00:00Z"}, {"post_id": 6}]

    monkeypatch.setattr(cli, "MetaculusClient", FakeClient)
    monkeypatch.setenv("MC_MAX_QUESTIONS_PER_RUN", "1")
    assert main(["watch", "--logbook-dir", str(tmp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["start"] and out["questions"] == 1 and out["post_ids"] == [5]
