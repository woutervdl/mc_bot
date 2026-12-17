"""Machineleesbaar logboek per voorspelling, en scores per schatter.

Elke regel in `notes/logboek/voorspellingen.jsonl` is één ingediende voorspelling:

    {"date": "2026-12-17", "post_id": 43327, "type": "binary",
     "estimates": {"buitenkant": 0.03, "binnenkant": 0.02, "tegenspraak": 0.05},
     "final": 0.03}

Waarden per vraagtype: een kans (binair), vijf percentielen (numeriek, discreet,
datum; datums als JJJJ-MM-DD) of {optie: kans} (meerkeuze).

Omdat elke schatter op dezelfde vraag wordt gescoord, kunnen we schatters
paarsgewijs vergelijken. Dat zegt bij weinig vragen veel meer dan twee
varianten op verschillende vragen.

De scores hier zijn eigen log-scores die de baseline-score van Metaculus
benaderen (0 = net zo goed als gokken, hoger is beter). Ze zijn bedoeld om
schatters onderling te vergelijken, niet om het klassement na te rekenen.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

from . import forecast, validation

DEFAULT_PATH = Path("notes/logboek/voorspellingen.jsonl")
BACKTEST_PATH = Path("notes/logboek/backtest.jsonl")
TYPES = ("binary", "numeric", "discrete", "date", "multiple_choice")


# ---------- waarden lezen ----------


def percentile_value(text) -> float:
    """Een getal, of een datum (JJJJ-MM-DD, UTC-middernacht) als unix-seconden."""
    if isinstance(text, (int, float)) and not isinstance(text, bool):
        return float(text)
    text = str(text).strip()
    if len(text) == 10 and text[4] == "-" and text[7] == "-":
        try:
            day = date.fromisoformat(text)
        except ValueError as exc:
            raise validation.ValidationError(f"Ongeldige datum: {text}.") from exc
        return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()
    try:
        return float(text)
    except ValueError as exc:
        raise validation.ValidationError(f"Geen getal of datum: {text}.") from exc


def _check_value(qtype: str, value, label: str):
    if qtype == "binary":
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0 <= value <= 1:
            raise validation.ValidationError(f"{label}: binaire waarde moet een kans tussen 0 en 1 zijn.")
        return float(value)
    if qtype == "multiple_choice":
        if not isinstance(value, dict) or not value:
            raise validation.ValidationError(f"{label}: meerkeuze vraagt {{optie: kans}}.")
        return validation.normalize_options({str(k): float(v) for k, v in value.items()})
    if not isinstance(value, list) or len(value) != 5:
        raise validation.ValidationError(f"{label}: geef vijf percentielen (P5..P95).")
    validation.validate_percentiles([percentile_value(v) for v in value])
    return value


def check_record(record: dict) -> dict:
    """Controleer een logregel; geeft een opgeschoonde kopie terug."""
    if not isinstance(record, dict):
        raise validation.ValidationError("Een logregel is een JSON-object.")
    qtype = record.get("type")
    if qtype not in TYPES:
        raise validation.ValidationError(f"type moet een van {', '.join(TYPES)} zijn.")
    if not isinstance(record.get("post_id"), int):
        raise validation.ValidationError("post_id moet een geheel getal zijn.")
    estimates = record.get("estimates")
    if not isinstance(estimates, dict) or not estimates:
        raise validation.ValidationError("estimates moet per schatter een waarde bevatten.")
    if "final" not in record:
        raise validation.ValidationError("final (de ingediende voorspelling) ontbreekt.")
    clean = dict(record)
    clean.setdefault("date", date.today().isoformat())
    clean["estimates"] = {str(k): _check_value(qtype, v, f"schatter {k}") for k, v in estimates.items()}
    clean["final"] = _check_value(qtype, record["final"], "final")
    if "leak" in clean and not isinstance(clean["leak"], bool):
        raise validation.ValidationError("leak moet true of false zijn.")
    if "as_of" in clean:
        try:
            date.fromisoformat(str(clean["as_of"]))
        except ValueError as exc:
            raise validation.ValidationError("as_of moet een datum zijn (JJJJ-MM-DD).") from exc
    return clean


def append(record: dict, path: Path = DEFAULT_PATH) -> dict:
    clean = check_record(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(clean, ensure_ascii=False) + "\n")
    return clean


def read(path: Path = DEFAULT_PATH) -> list[dict]:
    """Alle logregels; bij dezelfde vraag telt de laatste (een herinzending)."""
    if not path.exists():
        return []
    latest: dict[int, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            latest[rec["post_id"]] = rec
    return list(latest.values())


# ---------- scoren ----------


def score_binary(p: float, resolution: str) -> float:
    p = min(max(p, 0.001), 0.999)
    hit = p if resolution == "yes" else 1 - p
    return 100 * math.log2(hit / 0.5)


def score_options(probs: dict[str, float], resolution: str) -> float:
    n = len(probs)
    p = max(probs.get(resolution, 0.0), 0.001)
    return 100 * math.log(p * n) / math.log(n)


def _resolution_location(resolution: str, s: forecast.Scaling) -> float:
    if resolution == "below_lower_bound":
        return -math.inf
    if resolution == "above_upper_bound":
        return math.inf
    try:
        value = float(resolution)
    except ValueError:
        value = datetime.fromisoformat(resolution.replace("Z", "+00:00")).timestamp()
    return s.to_location(value)


def score_percentiles(values: list, resolution: str, s: forecast.Scaling) -> float:
    """50 * log2 van de kans in het juiste vak, gedeeld door die van een uniforme verdeling."""
    cdf = forecast.percentiles_to_cdf([percentile_value(v) for v in values], s)
    inner = len(cdf) - 1
    loc = _resolution_location(resolution, s)
    if loc < 0:
        mass, uniform = cdf[0], 1 / inner
    elif loc > 1:
        mass, uniform = 1 - cdf[-1], 1 / inner
    else:
        i = min(int(loc * inner), inner - 1)
        mass, uniform = cdf[i + 1] - cdf[i], 1 / inner
    return 50 * math.log2(max(mass, 1e-6) / uniform)


def score_value(qtype: str, value, resolution: str, scaling: forecast.Scaling | None = None) -> float:
    if qtype == "binary":
        return score_binary(float(value), resolution)
    if qtype == "multiple_choice":
        return score_options(value, resolution)
    if scaling is None:
        raise validation.ValidationError("Continue vraag zonder schaal; kan niet scoren.")
    return score_percentiles(value, resolution, scaling)


def score_record(record: dict, resolution: str, scaling: forecast.Scaling | None = None) -> dict:
    """Score van de eindvoorspelling en van elke schatter op één uitgekomen vraag."""
    qtype = record["type"]
    scores = {name: score_value(qtype, v, resolution, scaling) for name, v in record["estimates"].items()}
    scores["final"] = score_value(qtype, record["final"], resolution, scaling)
    return {k: round(v, 1) for k, v in scores.items()}


def summarize(scored: list[dict]) -> dict:
    """Gemiddelde score per schatter, en hoe vaak elke schatter de beste was."""
    totals: dict[str, list[float]] = {}
    wins: dict[str, int] = {}
    for row in scored:
        estimators = {k: v for k, v in row["scores"].items() if k != "final"}
        for k, v in row["scores"].items():
            totals.setdefault(k, []).append(v)
        if estimators:
            best = max(estimators, key=estimators.get)
            wins[best] = wins.get(best, 0) + 1
    return {
        "questions": len(scored),
        "mean_score": {k: round(sum(v) / len(v), 1) for k, v in totals.items()},
        "best_count": wins,
    }
