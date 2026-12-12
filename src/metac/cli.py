"""Opdrachtregeltool `metac`, gebruikt door de skills."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import budget, forecast, validation
from .client import MetaculusClient, MetaculusError


def _build_payload(args: argparse.Namespace) -> dict:
    percentiles = None
    if args.percentiles is not None:
        percentiles = [float(x) for x in args.percentiles.split(",")]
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

    submit = sub.add_parser("submit", help="Voorspelling met opmerking indienen")
    submit.add_argument("id", type=int, help="Post-id")
    submit.add_argument("--binary", type=float)
    submit.add_argument("--percentiles", help="P5,P25,P50,P75,P95")
    submit.add_argument("--options", help="optie=kans; optie=kans")
    submit.add_argument("--comment-file", required=True)
    submit.add_argument("--dry-run", action="store_true", help="Alleen lokaal valideren, geen netwerk")
    submit.add_argument(
        "--preview", action="store_true", help="Vraag ophalen en inzending opbouwen, maar niets versturen"
    )
    submit.set_defaults(func=cmd_submit)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (validation.ValidationError, MetaculusError, OSError, ValueError) as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
