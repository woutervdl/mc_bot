"""Opdrachtregeltool `metac`, gebruikt door de skills."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import budget, validation
from .client import MetaculusClient, MissingTokenError


def _build_payload(args: argparse.Namespace) -> dict:
    chosen = [a for a in (args.binary, args.percentiles, args.options) if a is not None]
    if len(chosen) != 1:
        raise validation.ValidationError(
            "Geef precies één van --binary, --percentiles of --options."
        )
    if args.binary is not None:
        return {"type": "binary", "probability": validation.clamp_binary(args.binary)}
    if args.percentiles is not None:
        values = [float(x) for x in args.percentiles.split(",")]
        return {"type": "percentiles", "values": validation.validate_percentiles(values)}
    probs = {}
    for part in args.options.split(";"):
        name, _, value = part.partition("=")
        probs[name.strip()] = float(value)
    return {"type": "options", "probabilities": validation.normalize_options(probs)}


def cmd_submit(args: argparse.Namespace) -> int:
    payload = _build_payload(args)
    comment = validation.check_comment(Path(args.comment_file).read_text(encoding="utf-8"))
    if args.dry_run:
        print(json.dumps({"question": args.id, "payload": payload, "comment_words": len(comment.split())}))
        return 0
    MetaculusClient().submit(args.id, payload, comment)
    print(f"Ingediend: vraag {args.id}")
    return 0


def cmd_budget(_: argparse.Namespace) -> int:
    print(budget.questions_allowed())
    return 0


def cmd_open(_: argparse.Namespace) -> int:
    print(json.dumps(MetaculusClient().open_questions(), indent=2))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    print(json.dumps(MetaculusClient().question(args.id), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="metac")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("budget", help="Aantal vragen dat deze run mag verwerken").set_defaults(func=cmd_budget)
    sub.add_parser("open", help="Open vragen zonder voorspelling").set_defaults(func=cmd_open)

    show = sub.add_parser("show", help="Eén vraag tonen")
    show.add_argument("id", type=int)
    show.set_defaults(func=cmd_show)

    submit = sub.add_parser("submit", help="Voorspelling met opmerking indienen")
    submit.add_argument("id", type=int)
    submit.add_argument("--binary", type=float)
    submit.add_argument("--percentiles", help="P5,P25,P50,P75,P95")
    submit.add_argument("--options", help="optie=kans; optie=kans")
    submit.add_argument("--comment-file", required=True)
    submit.add_argument("--dry-run", action="store_true", help="Alleen valideren, niets versturen")
    submit.set_defaults(func=cmd_submit)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (validation.ValidationError, MissingTokenError, NotImplementedError) as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
