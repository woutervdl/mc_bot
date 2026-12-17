"""Opdrachtregeltool `metac`, gebruikt door de skills."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from . import budget, forecast, news, validation
from .client import MetaculusClient, MetaculusError


def _percentile_value(text: str) -> float:
    """Een getal, of een datum (JJJJ-MM-DD, UTC-middernacht) voor datumvragen.

    Metaculus rekent datumvragen in unix-seconden; zo hoeft niemand dat met de
    hand om te rekenen."""
    text = text.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            day = date.fromisoformat(text)
        except ValueError as exc:
            raise validation.ValidationError(f"Ongeldige datum: {text}.") from exc
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()
    try:
        return float(text)
    except ValueError as exc:
        raise validation.ValidationError(f"Geen getal of datum: {text}.") from exc


def _build_payload(args: argparse.Namespace) -> dict:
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
    _print(MetaculusClient().open_questions(include_forecasted=args.all))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    _print(MetaculusClient().question(args.id))
    return 0


def cmd_news(args: argparse.Namespace) -> int:
    source = news.get_source(args.source)
    articles = source.search(args.query, days=args.days, limit=args.limit)
    _print({"source": source.name, "query": args.query, "articles": [a.to_dict() for a in articles]})
    return 0


def cmd_results(args: argparse.Namespace) -> int:
    rows = MetaculusClient().my_results(since=args.since, limit=args.limit)
    _print(rows)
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
    open_.set_defaults(func=cmd_open)

    show = sub.add_parser("show", help="Eén vraag tonen")
    show.add_argument("id", type=int, help="Post-id, het getal in metaculus.com/questions/<id>/")
    show.set_defaults(func=cmd_show)

    news_ = sub.add_parser("news", help="Recent nieuws zoeken (bron uit MC_NEWS_SOURCE, standaard google)")
    news_.add_argument("query", help='Zoekopdracht, bijvoorbeeld \'"Federal Reserve" rate\'')
    news_.add_argument("--days", type=int, default=30, help="Hoeveel dagen terug (1-90, standaard 30)")
    news_.add_argument("--limit", type=int, default=10, help="Hoeveel artikelen (1-50, standaard 10)")
    news_.add_argument("--source", help=f"Bron, overschrijft MC_NEWS_SOURCE ({', '.join(sorted(news.SOURCES))})")
    news_.set_defaults(func=cmd_news)

    results = sub.add_parser("results", help="Uitgekomen vragen met eigen voorspelling, uitkomst en score")
    results.add_argument("--since", help="Alleen vragen uitgekomen op of na deze datum (JJJJ-MM-DD)")
    results.add_argument("--limit", type=int, default=20, help="Hoeveel vragen hooguit (standaard 20)")
    results.set_defaults(func=cmd_results)

    submit = sub.add_parser("submit", help="Voorspelling met opmerking indienen")
    submit.add_argument("id", type=int, help="Post-id")
    submit.add_argument("--binary", type=float)
    submit.add_argument(
        "--percentiles", help="P5,P25,P50,P75,P95; bij datumvragen mogen het datums zijn (JJJJ-MM-DD)"
    )
    submit.add_argument("--options", help="optie=kans; optie=kans")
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
    except (validation.ValidationError, MetaculusError, news.NewsError, OSError, ValueError) as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
