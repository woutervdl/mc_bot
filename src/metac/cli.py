"""Opdrachtregeltool `metac`, gebruikt door de skills."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from . import budget, forecast, journal, markets, news, validation, watch
from .client import MetaculusClient, MetaculusError, closing_within


def _percentile_value(text: str) -> float:
    return journal.percentile_value(text)


def _build_payload(args: argparse.Namespace) -> dict:
    if args.group_file is not None:
        if any(x is not None for x in (args.binary, args.percentiles, args.options)):
            raise validation.ValidationError("Gebruik --group-file óf --binary/--percentiles/--options, niet beide.")
        return forecast.build_group_payload(json.loads(Path(args.group_file).read_text(encoding="utf-8")))
    percentiles = None
    if args.percentiles is not None:
        percentiles = [_percentile_value(x) for x in args.percentiles.split(",")]
    options = forecast.parse_options(args.options) if args.options is not None else None
    return forecast.build_payload(binary=args.binary, percentiles=percentiles, options=options)


def _print(data) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def cmd_submit(args: argparse.Namespace) -> int:
    payload = _build_payload(args)
    comment = validation.check_comment(Path(args.comment_file).read_text(encoding="utf-8"))
    if args.dry_run:
        print(json.dumps({"question": args.id, "payload": payload, "comment_words": len(comment.split())}))
        return 0
    result = MetaculusClient().submit(args.id, payload, comment, dry_run=args.preview)
    if args.preview:
        _print(result)
    else:
        print(f"Ingediend: vraag {args.id}")
    return 0


def cmd_budget(_: argparse.Namespace) -> int:
    print(budget.questions_allowed())
    return 0


def cmd_open(args: argparse.Namespace) -> int:
    questions = MetaculusClient().open_questions(include_forecasted=args.all)
    if args.closing_within is not None:
        questions = closing_within(questions, args.closing_within)
    _print(questions)
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    """Eén JSON-regel voor de workflow: moet er een run starten, en met hoeveel vragen?"""
    from datetime import date

    questions = MetaculusClient().open_questions()
    if args.closing_within is not None:
        questions = closing_within(questions, args.closing_within)
    done = watch.done_today(Path(args.logbook_dir), date.today())
    result = watch.plan(len(questions), done, args.max_per_day, budget.questions_allowed())
    result["post_ids"] = [q["post_id"] for q in questions][: result["questions"]]
    print(json.dumps(result, ensure_ascii=False))
    return 0


def cmd_coverage(args: argparse.Namespace) -> int:
    since = args.since or time.strftime("%Y-%m-%d", time.gmtime(time.time() - args.days * 86400))
    _print(MetaculusClient().coverage(args.tournament, since))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    _print(MetaculusClient().question(args.id))
    return 0


def cmd_comments(args: argparse.Namespace) -> int:
    _print(MetaculusClient().staff_comments(args.id, limit=args.limit))
    return 0


def cmd_news(args: argparse.Namespace) -> int:
    source = news.get_source(args.source)
    as_of = os.environ.get("MC_AS_OF")  # harde grens in een backtest: nooit nieuws van erna
    if as_of:
        args.before = min(args.before or as_of, as_of)
    if args.before:
        articles = source.search(args.query, days=args.days, limit=args.limit, before=args.before)
    else:
        articles = source.search(args.query, days=args.days, limit=args.limit)
    out = {"source": source.name, "query": args.query, "articles": [a.to_dict() for a in articles]}
    if args.before:
        out["before"] = args.before
    _print(out)
    return 0


def cmd_results(args: argparse.Namespace) -> int:
    rows = MetaculusClient().my_results(since=args.since, limit=args.limit)
    _print(rows)
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    if args.source == "polymarket":
        logged = journal.read(Path(args.journal))
        done = {r["post_id"] for r in logged if r.get("source") == args.source}
        _print(
            markets.PolymarketClient().questions(
                args.after, limit=args.limit, skip_ids=done, max_days=args.max_days, min_volume=args.min_volume
            )
        )
        return 0
    _print(
        MetaculusClient().backtest_questions(
            args.tournament, after=args.after, limit=args.limit, offset=args.offset
        )
    )
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    record = json.loads(Path(args.file).read_text(encoding="utf-8"))
    clean = journal.append(record, Path(args.journal))
    print(f"Gelogd: vraag {clean['post_id']} met {len(clean['estimates'])} schatters")
    return 0


def _outcome(record: dict, client: MetaculusClient, market_client: markets.PolymarketClient) -> dict:
    if record.get("source") == "polymarket":
        return {"scaling": None, **market_client.outcome(record["post_id"], record["as_of"])}
    info = client.resolution(record["post_id"], sub=record.get("sub"))
    return info if info["status"] == "resolved" else {**info, "resolution": None}


def cmd_score(args: argparse.Namespace) -> int:
    """Scoor elke schatter op uitgekomen vragen uit het logboek."""
    client, market_client = MetaculusClient(), markets.PolymarketClient()
    scored, open_count, leaks, missing = [], 0, 0, []
    for i, record in enumerate(journal.read(Path(args.journal))):
        if args.variant and record.get("variant") != args.variant:
            continue
        if record.get("leak") and not args.include_leaks:
            leaks += 1
            continue
        if i:
            time.sleep(args.pause)  # Cloudflare knijpt af na ~10 snelle verzoeken
        try:
            info = _outcome(record, client, market_client)
        except (MetaculusError, markets.MarketError) as exc:
            if exc.status != 404:
                raise
            missing.append(record["post_id"])  # vraag bestaat niet meer
            continue
        res = info["resolution"]
        if res in (None, "annulled", "ambiguous"):
            open_count += 1
            continue
        scores = journal.score_record(record, res, info["scaling"])
        if info.get("market_price") is not None:
            scores[journal.MARKET] = round(journal.score_binary(info["market_price"], res), 1)
        row = {"post_id": record["post_id"], "sub": record.get("sub"), "resolution": res, "scores": scores}
        if record.get("source"):
            row.update(variant=record.get("variant"), final=record["final"], market_price=info["market_price"])
        scored.append(row)
    out = {
        "summary": journal.summarize(scored),
        "not_resolved": open_count,
        "skipped_leaks": leaks,
        "missing": missing,
        "questions": scored,
    }
    versus = journal.compare_to_market(scored)
    if versus:
        out["versus_market"] = versus
        out["tempering"] = journal.tempering_report([r for r in scored if "market_price" in r])
    _print(out)
    return 0


def cmd_whoami(_: argparse.Namespace) -> int:
    _print(MetaculusClient().me())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="metac")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("budget", help="Aantal vragen dat deze run mag verwerken").set_defaults(func=cmd_budget)
    sub.add_parser("whoami", help="Test de verbinding: welk account hoort bij het token").set_defaults(
        func=cmd_whoami
    )
    open_ = sub.add_parser("open", help="Open vragen zonder voorspelling (toernooien uit MC_TOURNAMENTS)")
    open_.add_argument("--all", action="store_true", help="Ook vragen die al een voorspelling hebben")
    open_.add_argument(
        "--closing-within", type=float, metavar="UUR", help="Alleen vragen die binnen zoveel uur sluiten"
    )
    open_.set_defaults(func=cmd_open)

    w = sub.add_parser("watch", help="Check zonder Claude: open toernooivragen en ruimte onder het dagplafond")
    w.add_argument("--max-per-day", type=int, default=watch.DEFAULT_MAX_PER_DAY, help="Hooguit zoveel vragen per dag")
    w.add_argument("--closing-within", type=float, metavar="UUR", help="Alleen vragen die binnen zoveel uur sluiten")
    w.add_argument("--logbook-dir", default=str(watch.LOGBOOK_DIR), help="Map met de maandlogboeken")
    w.set_defaults(func=cmd_watch)

    cov = sub.add_parser("coverage", help="Hoeveel toernooivragen openden en op hoeveel de bot voorspelde")
    cov.add_argument("--tournament", default="minibench", help="Slug of id van het toernooi (standaard minibench)")
    cov.add_argument("--days", type=int, default=7, help="Hoeveel dagen terug (standaard 7)")
    cov.add_argument("--since", help="Vanaf deze datum (JJJJ-MM-DD), overschrijft --days")
    cov.set_defaults(func=cmd_coverage)

    show = sub.add_parser("show", help="Eén vraag tonen")
    show.add_argument("id", type=int, help="Post-id, het getal in metaculus.com/questions/<id>/")
    show.set_defaults(func=cmd_show)

    comments = sub.add_parser("comments", help="Opmerkingen van Metaculus-medewerkers (verduidelijkingen)")
    comments.add_argument("id", type=int, help="Post-id")
    comments.add_argument("--limit", type=int, default=10)
    comments.set_defaults(func=cmd_comments)

    news_ = sub.add_parser("news", help="Recent nieuws zoeken (bron uit MC_NEWS_SOURCE, standaard google)")
    news_.add_argument("query", help='Zoekopdracht, bijvoorbeeld \'"Federal Reserve" rate\'')
    news_.add_argument("--days", type=int, default=30, help="Hoeveel dagen terug (1-90, standaard 30)")
    news_.add_argument("--limit", type=int, default=10, help="Hoeveel artikelen (1-50, standaard 10)")
    news_.add_argument("--before", help="Alleen nieuws vóór deze datum (JJJJ-MM-DD), voor backtests")
    news_.add_argument("--source", help=f"Bron, overschrijft MC_NEWS_SOURCE ({', '.join(sorted(news.SOURCES))})")
    news_.set_defaults(func=cmd_news)

    results = sub.add_parser("results", help="Uitgekomen vragen met eigen voorspelling, uitkomst en score")
    results.add_argument("--since", help="Alleen vragen uitgekomen op of na deze datum (JJJJ-MM-DD)")
    results.add_argument("--limit", type=int, default=20, help="Hoeveel vragen hooguit (standaard 20)")
    results.set_defaults(func=cmd_results)

    bt = sub.add_parser("backtest", help="Uitgekomen vragen zonder uitkomst, om achteraf te voorspellen")
    bt.add_argument("--tournament", default="fall-futureeval-2026", help="Slug of id van het toernooi")
    bt.add_argument("--source", choices=("metaculus", "polymarket"), default="metaculus", help="Waar de vragen vandaan komen")
    bt.add_argument(
        "--after", default="2026-11-01", help="Alleen vragen die vanaf deze datum openden (na de kennisgrens)"
    )
    bt.add_argument("--max-days", type=int, default=45, help="Polymarket: hooguit zoveel dagen looptijd")
    bt.add_argument("--min-volume", type=float, default=10_000, help="Polymarket: minimaal handelsvolume in dollar")
    bt.add_argument(
        "--journal", default=str(journal.BACKTEST_PATH), help="Polymarket: sla vragen over die hier al in staan"
    )
    bt.add_argument("--limit", type=int, default=10)
    bt.add_argument("--offset", type=int, default=0, help="Sla de eerste N van de lijst van Metaculus over")
    bt.set_defaults(func=cmd_backtest)

    log = sub.add_parser("log", help="Voorspelling met alle schattingen toevoegen aan het logboek (JSONL)")
    log.add_argument("--file", required=True, help="JSON-bestand met post_id, type, estimates en final")
    log.add_argument("--journal", default=str(journal.DEFAULT_PATH), help="Pad naar het logboek")
    log.set_defaults(func=cmd_log)

    score = sub.add_parser("score", help="Scores per schatter op uitgekomen vragen uit het logboek")
    score.add_argument("--journal", default=str(journal.DEFAULT_PATH), help="Pad naar het logboek")
    score.add_argument("--include-leaks", action="store_true", help="Ook backtestvragen met een lek meetellen")
    score.add_argument("--variant", help="Alleen logregels van deze variant")
    score.add_argument("--pause", type=float, default=1.5, help="Seconden tussen verzoeken (rate limit)")
    score.set_defaults(func=cmd_score)

    submit = sub.add_parser("submit", help="Voorspelling met opmerking indienen")
    submit.add_argument("id", type=int, help="Post-id")
    submit.add_argument("--binary", type=float)
    submit.add_argument(
        "--percentiles", help="P5,P25,P50,P75,P95; bij datumvragen mogen het datums zijn (JJJJ-MM-DD)"
    )
    submit.add_argument("--options", help="optie=kans; optie=kans")
    submit.add_argument(
        "--group-file",
        help='Groepsvraag: JSON {"label": {"binary": 0.3} | {"percentiles": [...]} | {"options": {...}}} per open deelvraag',
    )
    submit.add_argument("--comment-file", required=True)
    submit.add_argument("--dry-run", action="store_true", help="Alleen lokaal valideren, geen netwerk")
    submit.add_argument(
        "--preview", action="store_true", help="Vraag ophalen en inzending opbouwen, maar niets versturen"
    )
    submit.set_defaults(func=cmd_submit)
    return parser


# Opties waarvan de waarde met een minteken kan beginnen (negatieve percentielen).
_NUMERIC_VALUE_FLAGS = ("--percentiles", "--binary")
_NEGATIVE_NUMBER = re.compile(r"^-\.?\d")


def _join_negative_values(argv: list[str]) -> list[str]:
    """argparse leest `--percentiles -20,-5,0,5,20` als twee opties. Plak een
    waarde die met een negatief getal begint vast aan zijn optie (`--percentiles=-20,...`)."""
    out: list[str] = []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in _NUMERIC_VALUE_FLAGS and i + 1 < len(argv) and _NEGATIVE_NUMBER.match(argv[i + 1]):
            out.append(f"{arg}={argv[i + 1]}")
            i += 2
            continue
        out.append(arg)
        i += 1
    return out


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    args = build_parser().parse_args(_join_negative_values(list(argv)))
    try:
        return args.func(args)
    except (validation.ValidationError, MetaculusError, markets.MarketError, news.NewsError, OSError, ValueError) as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
