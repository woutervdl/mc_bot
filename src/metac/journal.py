"""Machineleesbaar logboek per voorspelling, en scores per schatter.

Elke regel in `notes/logboek/voorspellingen.jsonl` is één ingediende voorspelling:

    {"date": "2026-12-17", "post_id": 43327, "type": "binary",
     "estimates": {"buitenkant": 0.03, "binnenkant": 0.02, "tegenspraak": 0.05},
     "final": 0.03}

Bij een groepsvraag krijgt elke deelvraag een eigen regel met `"sub": "<label>"`
en het type van de deelvraag.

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
SOURCES = ("polymarket",)  # zonder source: Metaculus
OUTSIDE_BASELINE = 0.05
TEMPER = 0.7  # vastgelegd op 30-12-2026, vóór ronde 2; niet bijstellen op vragen die al gescoord zijn
DOUBT = (0.10, 0.90)  # marktprijs hierbinnen: twijfelgeval
MARKET = "markt"  # naam van de marktprijs in de scores; geen schatter


# ---------- waarden lezen ----------


percentile_value = forecast.percentile_value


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
    if "source" in clean:
        if clean["source"] not in SOURCES:
            raise validation.ValidationError(f"source moet een van {', '.join(SOURCES)} zijn (of ontbreken bij Metaculus).")
        if "as_of" not in clean:
            raise validation.ValidationError("Een marktvraag heeft as_of nodig, voor de marktprijs van die dag.")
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
    """Alle logregels; bij dezelfde (deel)vraag telt de laatste (een herinzending).

    Marktvragen (met `source`) staan er per variant in, zodat varianten op dezelfde
    vraag naast elkaar te scoren zijn."""
    if not path.exists():
        return []
    latest: dict[tuple, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            source = rec.get("source")
            latest[(source, rec["post_id"], rec.get("sub"), rec.get("variant") if source else None)] = rec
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
    """Baseline-score van Metaculus voor continue vragen: 100 * ln(kans / basislijn) / 2.

    De basislijn is 0,05 buiten de grenzen; binnen de grenzen is de rest van de kans
    (1 min 0,05 per open grens) gelijk verdeeld over de vakken. Zie
    `evaluate_forecasts_baseline_accuracy` in scoring/score_math.py van Metaculus."""
    cdf = forecast.percentiles_to_cdf([percentile_value(v) for v in values], s)
    inner = len(cdf) - 1
    loc = _resolution_location(resolution, s)
    if loc < 0:
        mass, baseline = cdf[0], OUTSIDE_BASELINE
    elif loc > 1:
        mass, baseline = 1 - cdf[-1], OUTSIDE_BASELINE
    else:
        i = min(int(loc * inner), inner - 1)
        mass = cdf[i + 1] - cdf[i]
        baseline = (1 - OUTSIDE_BASELINE * (s.open_lower_bound + s.open_upper_bound)) / inner
    return 50 * math.log(max(mass, 1e-6) / baseline)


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
        estimators = {k: v for k, v in row["scores"].items() if k not in ("final", MARKET)}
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


def compare_to_market(scored: list[dict]) -> dict | None:
    """Gemiddeld verschil per vraag tussen de eindvoorspelling en de marktprijs, met standaardfout."""
    diffs = [r["scores"]["final"] - r["scores"][MARKET] for r in scored if MARKET in r["scores"]]
    if not diffs:
        return None
    n, mean = len(diffs), sum(diffs) / len(diffs)
    se = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (n - 1) / n) if n > 1 else None
    return {"questions": n, "final_minus_market": round(mean, 1), "standard_error": None if se is None else round(se, 1)}


def temper(p: float, factor: float = TEMPER) -> float:
    """Haal een kans richting 50% door de log-odds met `factor` te vermenigvuldigen."""
    p = min(max(p, 0.02), 0.98)
    odds = (p / (1 - p)) ** factor
    return odds / (1 + odds)


def tempering_report(rows: list[dict]) -> dict:
    """Eindvoorspelling, getemperde versie en markt, apart voor twijfelgevallen en de rest.

    `rows`: marktvragen met `final`, `market_price` en `resolution`."""
    groups: dict[str, list[dict]] = {"alles": [], "twijfel": [], "rest": []}
    for r in rows:
        if r.get("market_price") is None:
            continue
        groups["alles"].append(r)
        groups["twijfel" if DOUBT[0] <= r["market_price"] <= DOUBT[1] else "rest"].append(r)
    out = {}
    for name, items in groups.items():
        if not items:
            continue
        final = [score_binary(r["final"], r["resolution"]) for r in items]
        soft = [score_binary(temper(r["final"]), r["resolution"]) for r in items]
        market = [score_binary(r["market_price"], r["resolution"]) for r in items]
        n, diffs = len(items), [b - a for a, b in zip(final, soft)]
        mean = sum(diffs) / n
        se = math.sqrt(sum((d - mean) ** 2 for d in diffs) / (n - 1) / n) if n > 1 else None
        out[name] = {
            "questions": n,
            "final": round(sum(final) / n, 1),
            "tempered": round(sum(soft) / n, 1),
            "market": round(sum(market) / n, 1),
            "tempered_minus_final": round(mean, 1),
            "standard_error": None if se is None else round(se, 1),
        }
    return out
