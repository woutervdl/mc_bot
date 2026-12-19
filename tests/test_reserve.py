import json
from datetime import date
from pathlib import Path

import pytest

from metac import reserve
from metac.client import MetaculusClient

from conftest import make_post

REPO = Path(__file__).resolve().parents[1]
COMMENT = "This forecast rests on a base rate and recent news, weighed carefully. " * 6


def client(fake):
    return MetaculusClient(transport=fake, retry_wait=0)


def answer(spec, comment=COMMENT):
    return "Reasoning...\n```json\n" + json.dumps({"forecast": spec, "comment": comment}) + "\n```"


def test_system_prompt_contains_the_skills_without_frontmatter():
    system = reserve.build_system(REPO)
    assert "Kalibreren" in system and "Vraag lezen" in system
    assert "description:" not in system


def test_parse_answer_binary_and_group():
    payload, comment, _ = reserve.parse_answer(answer({"binary": 0.995}), {"type": "binary"})
    assert payload == {"type": "binary", "probability": 0.98}
    payload, _, _ = reserve.parse_answer(answer({"group": {"A": {"binary": 0.2}}}), {"type": "group"})
    assert payload["type"] == "group"


@pytest.mark.parametrize(
    "text",
    ["geen json", answer({"binary": 0.3}, comment="te kort"), answer({"binary": 0.3, "options": {"a": 1}}),
     answer({"group": {"A": {"binary": 0.2}}})],
)
def test_parse_answer_rejects_bad_output(text):
    with pytest.raises(Exception):
        reserve.parse_answer(text, {"type": "binary"})


def _open(fake):
    fake.add("GET", "/users/me/", {"id": 7, "username": "bot"})
    fake.add("GET", "/posts/", {"results": [make_post(101, 201), make_post(102, 202)], "next": None})
    fake.add("GET", "/posts/101/", make_post(101, 201))
    fake.add("GET", "/posts/102/", make_post(102, 202))


def test_dry_run_calls_no_model_and_submits_nothing(fake, tmp_path):
    _open(fake)
    out = reserve.run(client(fake), None, REPO, tmp_path / "j.jsonl", 4, today=date(2026, 12, 19), log=lambda *_: None)
    assert out["dry_run"] and out["submitted"] == []
    assert fake.posted("/questions/forecast/") == []


def test_run_submits_logs_and_survives_a_bad_answer(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("MC_MAX_QUESTIONS_PER_RUN", "10")
    _open(fake)
    fake.add("POST", "/questions/forecast/", {})
    fake.add("POST", "/comments/create/", {})
    answers = iter([answer({"binary": 0.3}), "kapot"])
    out = reserve.run(client(fake), lambda s, p: next(answers), REPO, tmp_path / "j.jsonl", 4, log=lambda *_: None)
    assert out["submitted"] == [101]
    assert out["failed"][0]["post_id"] == 102
    rec = json.loads((tmp_path / "j.jsonl").read_text())
    assert rec["estimates"] == {"reservebot": 0.3} and rec["variant"] == "reservebot-v1"


def test_run_respects_budget(fake, tmp_path, monkeypatch):
    monkeypatch.setenv("MC_MAX_QUESTIONS_PER_RUN", "1")
    _open(fake)
    out = reserve.run(client(fake), None, REPO, tmp_path / "j.jsonl", 4, log=lambda *_: None)
    assert [c["path"] for c in fake.calls].count("/posts/102/") == 0


def test_main_without_key_is_a_dry_run(fake, monkeypatch, capsys):
    from metac import client as client_mod

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    monkeypatch.setattr(client_mod, "_urllib_transport", fake)
    _open(fake)
    assert reserve.main(["--repo", str(REPO)]) == 0
    assert "droge run" in capsys.readouterr().out
    assert fake.posted("/questions/forecast/") == []
