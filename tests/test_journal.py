import json
import math

import pytest

from metac import forecast, journal
from metac.cli import main
from metac.validation import ValidationError

from conftest import NUMERIC_FIELDS, make_post

BINARY = {"post_id": 1, "type": "binary", "estimates": {"buitenkant": 0.2, "binnenkant": 0.6}, "final": 0.4}


def test_check_record_accepts_and_rejects():
    assert journal.check_record(BINARY)["final"] == 0.4
    with pytest.raises(ValidationError):
        journal.check_record({**BINARY, "estimates": {}})
    with pytest.raises(ValidationError):
        journal.check_record({**BINARY, "type": "numeric", "final": [1, 2, 3]})
    with pytest.raises(ValidationError):
        journal.check_record({**BINARY, "estimates": {"a": 1.5}})


def test_date_percentiles_are_accepted():
    rec = {"post_id": 2, "type": "date", "estimates": {"a": ["2027-01-01", "2027-03-01", "2027-06-01", "2027-09-01", "2028-01-01"]},
           "final": ["2027-01-01", "2027-03-01", "2027-06-01", "2027-09-01", "2028-01-01"]}
    journal.check_record(rec)


def test_resubmission_replaces_earlier_line(tmp_path):
    path = tmp_path / "v.jsonl"
    journal.append(BINARY, path)
    journal.append({**BINARY, "final": 0.5}, path)
    assert [r["final"] for r in journal.read(path)] == [0.5]


def test_binary_scores_reward_the_right_side():
    assert journal.score_binary(0.5, "yes") == 0
    assert journal.score_binary(0.9, "yes") > 0 > journal.score_binary(0.9, "no")
    assert journal.score_binary(0.0, "no") == pytest.approx(100, abs=1)


def test_option_scores():
    probs = {"A": 0.5, "B": 0.25, "C": 0.25}
    assert journal.score_options({"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}, "A") == pytest.approx(0)
    assert journal.score_options(probs, "A") > 0 > journal.score_options(probs, "B")


def test_continuous_score_prefers_distribution_near_outcome():
    s = forecast.Scaling(0.0, 100.0, None, False, True)
    near = journal.score_percentiles([40, 45, 50, 55, 60], "50", s)
    far = journal.score_percentiles([70, 75, 80, 85, 90], "50", s)
    assert near > 0 > far
    above = journal.score_percentiles([40, 45, 50, 55, 60], "above_upper_bound", s)
    assert above < near


def test_outcome_outside_bound_uses_metaculus_baseline(monkeypatch):
    """Buiten een open grens is de basislijn 0,05, niet één vak."""
    s = forecast.Scaling(0.0, 100.0, None, False, True)
    cdf = [0.9 * i / 200 for i in range(201)]
    monkeypatch.setattr(forecast, "percentiles_to_cdf", lambda *_: cdf)
    values = [1, 2, 3, 4, 5]
    assert journal.score_percentiles(values, "above_upper_bound", s) == pytest.approx(50 * math.log(0.1 / 0.05))
    assert journal.score_percentiles(values, "50", s) == pytest.approx(50 * math.log(0.9 / 0.95))


def test_score_skips_deleted_questions(tmp_path, fake, monkeypatch, capsys):
    from metac import client as client_mod

    monkeypatch.setattr(client_mod, "_urllib_transport", fake)  # kent geen enkele vraag: 404
    path = tmp_path / "v.jsonl"
    journal.append({**BINARY, "post_id": 43327}, path)
    assert main(["score", "--journal", str(path), "--pause", "0"]) == 0
    assert json.loads(capsys.readouterr().out)["missing"] == [43327]


def test_summary_counts_best_estimator():
    rows = [{"scores": {"a": 10, "b": 5, "final": 8}}, {"scores": {"a": -3, "b": 2, "final": 0}}]
    out = journal.summarize(rows)
    assert out["mean_score"]["a"] == 3.5 and out["best_count"] == {"a": 1, "b": 1}


def test_cli_log_and_score(tmp_path, fake, monkeypatch, capsys):
    from metac import client as client_mod

    monkeypatch.setattr(client_mod, "_urllib_transport", fake)
    path = tmp_path / "v.jsonl"
    f = tmp_path / "r.json"
    f.write_text(json.dumps(BINARY))
    assert main(["log", "--file", str(f), "--journal", str(path)]) == 0
    num = {"post_id": 2, "type": "numeric", "estimates": {"a": [40, 45, 50, 55, 60]}, "final": [40, 45, 50, 55, 60]}
    f.write_text(json.dumps(num))
    assert main(["log", "--file", str(f), "--journal", str(path)]) == 0
    capsys.readouterr()

    fake.add("GET", "/posts/1/", make_post(1, 11, status="resolved", resolution="no"))
    fake.add("GET", "/posts/2/", make_post(2, 12, qtype="numeric", status="open", **NUMERIC_FIELDS))
    assert main(["score", "--journal", str(path), "--pause", "0"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["not_resolved"] == 1
    assert out["summary"]["best_count"] == {"buitenkant": 1}
    assert out["questions"][0]["scores"]["buitenkant"] > 0


def test_score_skips_leaks_unless_asked(tmp_path, fake, monkeypatch, capsys):
    from metac import client as client_mod

    monkeypatch.setattr(client_mod, "_urllib_transport", fake)
    path = tmp_path / "b.jsonl"
    journal.append({**BINARY, "post_id": 5, "as_of": "2026-10-01", "leak": True}, path)
    fake.add("GET", "/posts/5/", make_post(5, 15, status="resolved", resolution="yes"))
    assert main(["score", "--journal", str(path), "--pause", "0"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["skipped_leaks"] == 1 and out["summary"]["questions"] == 0
    assert main(["score", "--journal", str(path), "--pause", "0", "--include-leaks"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["questions"] == 1


def test_leak_and_as_of_are_checked():
    with pytest.raises(ValidationError):
        journal.check_record({**BINARY, "leak": "ja"})
    with pytest.raises(ValidationError):
        journal.check_record({**BINARY, "as_of": "oktober"})
