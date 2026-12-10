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


def test_real_submit_without_token_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.delenv("METACULUS_TOKEN", raising=False)
    rc = main(["submit", "1", "--binary", "0.5", "--comment-file", _comment(tmp_path)])
    assert rc == 1


def test_budget_from_env(monkeypatch, capsys):
    monkeypatch.setenv("MC_MAX_QUESTIONS_PER_RUN", "2")
    assert main(["budget"]) == 0
    assert capsys.readouterr().out.strip() == "2"
