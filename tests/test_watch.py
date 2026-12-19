from datetime import date

from metac import watch


def test_done_today_counts_only_todays_rows(tmp_path):
    (tmp_path / "2026-12.md").write_text(
        "| datum | vraag-id |\n|---|---|\n| 2026-12-18 | 1 |\n| 2026-12-19 | 2 |\n|2026-12-19| 3 |\nvrije tekst 2026-12-19\n",
        encoding="utf-8",
    )
    assert watch.done_today(tmp_path, date(2026, 12, 19)) == 2
    assert watch.done_today(tmp_path, date(2027, 1, 1)) == 0  # maandbestand bestaat nog niet


def test_plan_respects_open_day_cap_and_run_budget():
    assert watch.plan(0, 0, 8, 4)["start"] is False
    capped = watch.plan(5, 7, 8, 4)
    assert capped["questions"] == 1 and capped["start"]
    full = watch.plan(5, 8, 8, 4)
    assert full["start"] is False and "dagplafond" in full["reason"]
    assert watch.plan(10, 0, 8, 2)["questions"] == 2
