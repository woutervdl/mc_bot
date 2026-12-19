"""Reservebot: vult open vragen in die de hoofdbot (Claude Code) heeft laten liggen.

Toernooivragen staan maar ongeveer drie uur open. De hoofdbot draait een paar keer
per week en mist er dus veel. De reservebot draait vaak (GitHub Actions) en doet
per vraag één aanroep naar de Claude API met web search, met dezelfde skills als
prompt. Eén schatting per vraag, geen drie rollen: dat houdt hem goedkoop.

Zonder API-sleutel doet hij een droge run: hij kiest vragen en bouwt prompts, maar
roept het model niet aan en dient niets in. Zo kost hij niets tot iemand bewust
een sleutel toevoegt.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from . import budget, forecast, journal, validation
from .client import MetaculusClient, MetaculusError

DEFAULT_MODEL = "claude-opus-5-5"
VARIANT = "reservebot-v1"
SKILL_FILES = (
    "vraag-lezen/SKILL.md",
    "onderzoek/SKILL.md",
    "voorspellen/vraagtypes.md",
    "kalibreren/SKILL.md",
)
MAX_PAUSE_RESUMES = 5

# (system, prompt) -> antwoordtekst van het model
Ask = Callable[[str, str], str]


class ReserveError(RuntimeError):
    pass


# ---------- prompt ----------


def _strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4 :].lstrip()
    return text


def load_skills(repo: Path) -> str:
    parts = []
    for rel in SKILL_FILES:
        path = repo / ".claude" / "skills" / rel
        parts.append(f"<skill bestand=\"{rel}\">\n{_strip_frontmatter(path.read_text(encoding='utf-8'))}\n</skill>")
    return "\n\n".join(parts)


SYSTEM_TEMPLATE = """Je bent de reservebot van een Metaculus-voorspellingsbot. Je voorspelt één vraag \
zelfstandig, zonder hulp van een mens, en je antwoord wordt automatisch ingediend.

Volg de werkwijze uit de skills hieronder. Ze zijn geschreven voor een agent met subagents; jij \
doet alles in één beurt:
- Lees de vraag zoals in vraag-lezen.
- Doe onderzoek zoals in onderzoek, met de tool web_search in plaats van `metac news`. \
Hooguit zes zoekopdrachten. Noem alleen bronnen die je echt hebt gevonden.
- Maak één schatting: begin bij het basiscijfer, pas aan voor het nieuws, en schrijf daarna \
het sterkste argument voor de andere uitkomst op voordat je je getal vastzet.
- Toets je getal met kalibreren.

Eindig je antwoord met precies één JSON-blok tussen ```json en ```, met deze velden:
- "forecast": één van {{"binary": kans}}, {{"percentiles": [P5, P25, P50, P75, P95]}} \
(datums als "JJJJ-MM-DD"), {{"options": {{"optie": kans, ...}}}} met de optienamen exact zoals \
in de vraag, of bij een groepsvraag {{"group": {{"label": {{"binary": kans}}, ...}}}} met een \
voorspelling voor elke open deelvraag.
- "comment": een Engelse opmerking van 80 tot 200 woorden met de voorspelling, het basiscijfer, \
de twee of drie belangrijkste argumenten en de bronnen. Deze opmerking moet je echte redenering \
weergeven; dat is een eis van het toernooi.

{skills}"""


def build_system(repo: Path) -> str:
    return SYSTEM_TEMPLATE.format(skills=load_skills(repo))


def build_prompt(detail: dict, today: date) -> str:
    return (
        f"Vandaag is het {today.isoformat()}. Voorspel deze Metaculus-vraag "
        f"(uitvoer van `metac show {detail['post_id']}`):\n\n"
        f"```json\n{json.dumps(detail, indent=2, ensure_ascii=False)}\n```"
    )


# ---------- antwoord ----------

_JSON_BLOCK = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def parse_answer(text: str, detail: dict) -> tuple[dict, str, dict]:
    """(payload, opmerking, ruwe voorspelling) uit het antwoord van het model."""
    blocks = _JSON_BLOCK.findall(text or "")
    if not blocks:
        raise ReserveError("Geen JSON-blok in het antwoord.")
    try:
        data = json.loads(blocks[-1])
    except json.JSONDecodeError as exc:
        raise ReserveError(f"JSON-blok is ongeldig: {exc}") from exc
    spec = data.get("forecast")
    comment = validation.check_comment(str(data.get("comment") or ""))
    if not isinstance(spec, dict) or len(spec) != 1:
        raise ReserveError("forecast moet precies één soort voorspelling bevatten.")
    kind, value = next(iter(spec.items()))
    if detail.get("type") == "group":
        if kind != "group":
            raise ReserveError("Groepsvraag, maar forecast is geen group.")
        return forecast.build_group_payload(value), comment, spec
    if kind == "group":
        raise ReserveError("Gewone vraag, maar forecast is een group.")
    return forecast.build_group_payload({"x": spec})["forecasts"]["x"], comment, spec


def _journal_records(detail: dict, spec: dict) -> list[dict]:
    kind, value = next(iter(spec.items()))
    if kind == "group":
        types = {s["label"]: s["type"] for s in detail.get("subquestions", [])}
        return [
            {"post_id": detail["post_id"], "sub": label, "type": types.get(label, "binary"),
             "variant": VARIANT, "estimates": {"reservebot": v}, "final": v}
            for label, sub in value.items()
            for v in sub.values()
        ]
    return [{"post_id": detail["post_id"], "type": detail["type"], "variant": VARIANT,
             "estimates": {"reservebot": value}, "final": value}]


# ---------- model ----------


def has_credentials() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def make_ask(model: str) -> Ask:
    """Echte aanroep van de Claude API (alleen met sleutel; vereist de extra `reserve`)."""
    import anthropic  # pas hier: zonder sleutel is het pakket niet nodig

    client = anthropic.Anthropic()
    tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 6}]

    def ask(system: str, prompt: str) -> str:
        messages: list = [{"role": "user", "content": prompt}]
        container = None
        for _ in range(MAX_PAUSE_RESUMES + 1):
            kwargs = dict(
                model=model,
                max_tokens=64000,
                system=system,
                messages=messages,
                tools=tools,
                thinking={"type": "adaptive"},
                output_config={"effort": "medium"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            if container:
                kwargs["container"] = container
            with client.beta.messages.stream(**kwargs) as stream:
                response = stream.get_final_message()
            if getattr(response, "container", None):
                container = response.container.id
            if response.stop_reason != "pause_turn":
                break
            messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "pause_turn":
            raise ReserveError("Model bleef gepauzeerd na meerdere hervattingen.")
        if response.stop_reason == "refusal":
            raise ReserveError("Model weigerde de vraag.")
        if response.stop_reason == "max_tokens":
            raise ReserveError("Antwoord afgekapt (max_tokens).")
        return "".join(b.text for b in response.content if b.type == "text")

    return ask


# ---------- run ----------


def run(
    client: MetaculusClient,
    ask: Ask | None,
    repo: Path,
    journal_path: Path,
    max_questions: int,
    today: date | None = None,
    log=print,
) -> dict:
    """Voorspel open vragen zonder voorspelling. Met ask=None: droge run."""
    today = today or datetime.now(timezone.utc).date()
    limit = min(max_questions, budget.questions_allowed())
    open_qs = sorted(client.open_questions(), key=lambda q: q.get("scheduled_close_time") or "")
    chosen = open_qs[:limit]
    log(f"{len(open_qs)} open vragen zonder voorspelling; deze run: {len(chosen)}.")
    system = build_system(repo)
    result = {"submitted": [], "failed": [], "dry_run": ask is None}
    for q in chosen:
        pid = q["post_id"]
        try:
            detail = client.question(pid)
            prompt = build_prompt(detail, today)
            if ask is None:
                log(f"[droog] {pid} ({detail['type']}): prompt van {len(system) + len(prompt)} tekens, niet verstuurd.")
                continue
            payload, comment, spec = parse_answer(ask(system, prompt), detail)
            client.submit(pid, payload, comment)
            for rec in _journal_records(detail, spec):
                journal.append(rec, journal_path)
            result["submitted"].append(pid)
            log(f"Ingediend: {pid} {json.dumps(spec, ensure_ascii=False)}")
        except (ReserveError, MetaculusError, validation.ValidationError) as exc:
            result["failed"].append({"post_id": pid, "error": str(exc)})
            log(f"Mislukt: {pid}: {exc}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="metac-reserve", description=__doc__.splitlines()[0])
    parser.add_argument("--max", type=int, default=4, help="Hooguit zoveel vragen per run")
    parser.add_argument("--model", default=os.environ.get("MC_RESERVE_MODEL", DEFAULT_MODEL))
    parser.add_argument("--repo", default=".", help="Map met .claude/skills")
    parser.add_argument("--journal", default=str(journal.DEFAULT_PATH))
    parser.add_argument("--dry-run", action="store_true", help="Nooit het model aanroepen of indienen")
    args = parser.parse_args(argv)

    dry = args.dry_run or not has_credentials()
    if dry and not args.dry_run:
        print("Geen ANTHROPIC_API_KEY: droge run, er wordt niets aangeroepen of ingediend.")
    ask = None if dry else make_ask(args.model)
    try:
        result = run(MetaculusClient(), ask, Path(args.repo), Path(args.journal), args.max)
    except MetaculusError as exc:
        print(f"Fout: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result["failed"] and not result["submitted"] else 0


if __name__ == "__main__":
    sys.exit(main())
