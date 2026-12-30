"""Van een voorspelling uit de CLI of MCP naar het formaat dat Metaculus wil.

Alles hier is pure rekenkunde zonder netwerk, zodat het volledig te testen is.

Payload-vormen (vraagtype-onafhankelijk, zoals de bot ze opgeeft):
    {"type": "binary", "probability": 0.37}
    {"type": "percentiles", "values": [p5, p25, p50, p75, p95]}
    {"type": "options", "probabilities": {"optie": kans, ...}}

Metaculus wil voor numerieke, discrete en datumvragen een volledige CDF
(201 punten, of minder bij discrete vragen). `percentiles_to_cdf` bouwt die
uit vijf percentielen, naar het voorbeeld van Metaculus' eigen
forecasting-tools, maar zonder numpy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone

from . import validation

PERCENTILE_LEVELS = (0.05, 0.25, 0.50, 0.75, 0.95)
DEFAULT_CDF_SIZE = 201
MAX_PMF_DEFAULT = 0.2  # maximale stap per bucket bij 200 buckets
MIN_STEP_TOTAL = 0.01  # minimale totale "vloer" die over alle buckets wordt verdeeld
OPEN_BOUND_MIN_MASS = 0.001


def build_payload(
    binary: float | None = None,
    percentiles: list[float] | None = None,
    options: dict[str, float] | None = None,
) -> dict:
    """Maak een gevalideerde payload van precies één soort voorspelling."""
    chosen = [a for a in (binary, percentiles, options) if a is not None]
    if len(chosen) != 1:
        raise validation.ValidationError(
            "Geef precies één van --binary, --percentiles of --options."
        )
    if binary is not None:
        return {"type": "binary", "probability": validation.clamp_binary(binary)}
    if percentiles is not None:
        return {"type": "percentiles", "values": validation.validate_percentiles(list(percentiles))}
    return {"type": "options", "probabilities": validation.normalize_options(dict(options or {}))}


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


def build_group_payload(forecasts: dict) -> dict:
    """{label: {"binary": p} | {"percentiles": [...]} | {"options": {...}}} -> groepspayload.

    Percentielen mogen datums zijn (JJJJ-MM-DD), net als bij --percentiles."""
    if not isinstance(forecasts, dict) or not forecasts:
        raise validation.ValidationError("Geef per deelvraag een voorspelling: {label: {\"binary\": 0.3}, ...}.")
    out: dict[str, dict] = {}
    for label, spec in forecasts.items():
        if not isinstance(spec, dict) or len(spec) != 1 or next(iter(spec)) not in ("binary", "percentiles", "options"):
            raise validation.ValidationError(
                f"Deelvraag '{label}': geef precies één van binary, percentiles of options."
            )
        kind, value = next(iter(spec.items()))
        if kind == "binary":
            out[str(label)] = build_payload(binary=float(value))
        elif kind == "percentiles":
            out[str(label)] = build_payload(percentiles=[percentile_value(v) for v in value])
        else:
            out[str(label)] = build_payload(options={str(k): float(v) for k, v in value.items()})
    return {"type": "group", "forecasts": out}


def parse_options(text: str) -> dict[str, float]:
    """'Ja=0.6; Nee=0.4' -> {'Ja': 0.6, 'Nee': 0.4}."""
    probs: dict[str, float] = {}
    for part in text.split(";"):
        if not part.strip():
            continue
        name, sep, value = part.rpartition("=")
        if not sep or not name.strip():
            raise validation.ValidationError(f"Optie '{part.strip()}' heeft niet de vorm naam=kans.")
        probs[name.strip()] = float(value)
    return probs


@dataclass(frozen=True)
class Scaling:
    """De x-as van een continue vraag, zoals Metaculus die beschrijft."""

    range_min: float
    range_max: float
    zero_point: float | None
    open_lower_bound: bool
    open_upper_bound: bool
    cdf_size: int = DEFAULT_CDF_SIZE

    def __post_init__(self) -> None:
        if not self.range_max > self.range_min:
            raise validation.ValidationError("range_max moet groter zijn dan range_min.")
        if self.cdf_size < 3:
            raise validation.ValidationError(f"CDF-grootte {self.cdf_size} is te klein.")
        if self.zero_point is not None and self.range_min <= self.zero_point <= self.range_max:
            raise validation.ValidationError("zero_point ligt binnen het bereik; ongeldige log-schaal.")

    def to_location(self, value: float) -> float:
        """Echte waarde -> positie op de as (0 = range_min, 1 = range_max)."""
        lo, hi, zp = self.range_min, self.range_max, self.zero_point
        if zp is None:
            return (value - lo) / (hi - lo)
        ratio = (hi - zp) / (lo - zp)
        inner = (value - lo) * (ratio - 1) + (hi - lo)
        if inner <= 0:
            return -math.inf
        return (math.log(inner) - math.log(hi - lo)) / math.log(ratio)

    def to_value(self, location: float) -> float:
        lo, hi, zp = self.range_min, self.range_max, self.zero_point
        if zp is None:
            return lo + (hi - lo) * location
        ratio = (hi - zp) / (lo - zp)
        return lo + (hi - lo) * (ratio**location - 1) / (ratio - 1)


def _anchor_points(values: list[float], s: Scaling) -> list[tuple[float, float]]:
    """(positie, cumulatieve kans)-punten, inclusief de grenzen van de vraag."""
    # Bij een gesloten grens blijft een percentiel net binnen het bereik. De marge ligt in de
    # schaal van de vraag (een tiende vak), niet in de eenheid: op een log-as is "1% van het
    # bereik" een flink stuk van de as, en zou het de mediaan verschuiven.
    margin = 0.1 / (s.cdf_size - 1)
    points = []
    for level, value in zip(PERCENTILE_LEVELS, values):
        loc = s.to_location(value)
        if not s.open_lower_bound:
            loc = max(loc, margin)
        if not s.open_upper_bound:
            loc = min(loc, 1 - margin)
        points.append((level, loc))
    if not all(math.isfinite(loc) for _, loc in points):
        raise validation.ValidationError("Percentiel ligt onder het nulpunt van de log-schaal.")

    # Vallen percentielen samen op de marge bij een gesloten grens, dan ligt de kans daartussen
    # op de grens zelf. Onderaan telt dan de hoogste kans (P25 op de grens: 25% ligt daar),
    # bovenaan de laagste (P75 op de grens: 25% ligt daar).
    while len(points) > 1 and points[0][1] == points[1][1] == margin:
        points.pop(0)
    while len(points) > 1 and points[-1][1] == points[-2][1] == 1 - margin:
        points.pop()
    if len(points) < 2:
        raise validation.ValidationError("Percentielen vallen allemaal samen; kan geen CDF maken.")

    below, above = [], []
    if points[0][1] > 0:
        below = _tail_points(points[0], points[1], 0.0, s.open_lower_bound)
    if points[-1][1] < 1:
        above = _tail_points(points[-1], points[-2], 1.0, s.open_upper_bound, upper=True)
    points = below[::-1] + points + above

    # Strikt oplopende posities; vallen twee punten toch samen, dan telt de hoogste kans.
    merged: list[tuple[float, float]] = []
    for level, loc in points:
        if merged and loc <= merged[-1][0]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], level))
        else:
            merged.append((loc, level))
    if len(merged) < 2:
        raise validation.ValidationError("Percentielen vallen allemaal samen; kan geen CDF maken.")
    return merged


def _tail_points(
    edge: tuple[float, float],
    inner: tuple[float, float],
    bound: float,
    is_open: bool,
    upper: bool = False,
) -> list[tuple[float, float]]:
    """(kans, positie)-punten tussen het buitenste percentiel en de grens, naar buiten toe.

    De staart loopt vanaf P5 (of P95) door met de halve helling van het
    buitenste segment (P5-P25 of P75-P95): dikker dan de kern, maar hij raakt
    nul als de grens ver weg ligt. Zo komt er geen kans terecht op waarden ver
    van de verdeling, zoals datums in het verleden of 2,5% voorbij een open
    grens. Wat bij een open grens nog niet op is, ligt voorbij de grens: ligt P95
    er vlak voor, dan is dat bijna 5%. De vloer van Metaculus (0,1%) komt er in
    `_standardize` bij.
    """
    (edge_level, edge_loc), (inner_level, inner_loc) = edge, inner
    tail = 1 - edge_level if upper else edge_level

    def level(mass: float) -> float:
        return 1 - mass if upper else mass

    cap = tail if is_open else 0.0
    width = abs(inner_loc - edge_loc)
    if width == 0:
        return [(level(cap), bound)]
    slope = abs(inner_level - edge_level) / width / 2
    reach = tail / slope  # afstand waarop de staart nul raakt
    if reach >= abs(edge_loc - bound):
        mass = min(max(tail - slope * abs(edge_loc - bound), 0.0), cap)
        return [(level(mass), bound)]
    zero = edge_loc + reach if upper else edge_loc - reach
    return [(level(0.0), zero), (level(0.0), bound)]


def _interpolate(points: list[tuple[float, float]], x: float) -> float:
    """Lineair interpoleren, en lineair doortrekken buiten de punten."""
    if x <= points[0][0]:
        (x0, y0), (x1, y1) = points[0], points[1]
    elif x >= points[-1][0]:
        (x0, y0), (x1, y1) = points[-2], points[-1]
    else:
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            if x0 <= x <= x1:
                break
    y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return min(max(y, 0.0), 1.0)


def max_pmf(cdf_size: int) -> float:
    return MAX_PMF_DEFAULT * (DEFAULT_CDF_SIZE - 1) / (cdf_size - 1)


def _spill_to_neighbours(pmf: list[float], cap: float) -> list[float]:
    """Begrens elk vak op `cap` en schuif het teveel naar de dichtstbijzijnde vakken met ruimte.

    Het teveel over de hele as verdelen zou de percentielen verderop verschuiven, terwijl de
    schatter die niet anders bedoelde. Links en rechts krijgen elk de helft; zit één kant vol,
    dan gaat de rest naar de andere kant."""
    if sum(pmf) > cap * len(pmf) + 1e-9:
        raise validation.ValidationError("Kan de CDF niet binnen de regels brengen.")
    out = [min(p, cap) for p in pmf]

    def push(index: int, step: int, amount: float) -> float:
        i = index + step
        while amount > 1e-15 and 0 <= i < len(out):
            moved = min(cap - out[i], amount)
            out[i] += moved
            amount -= moved
            i += step
        return amount

    for i, p in enumerate(pmf):
        excess = p - cap
        if excess > 0:
            rest = push(i, -1, excess / 2) + push(i, 1, excess / 2)
            rest = push(i, -1, rest)
            push(i, 1, rest)
    return out


def _standardize(cdf: list[float], s: Scaling) -> list[float]:
    """Breng een ruwe CDF binnen de regels van Metaculus.

    - geen kans buiten een gesloten grens, minstens 0,1% buiten een open grens;
    - elke stap minstens een klein beetje omhoog;
    - geen enkele stap groter dan de maximale bucket-kans.
    """
    n = len(cdf)
    lower_open, upper_open = s.open_lower_bound, s.open_upper_bound
    base = 0.0 if lower_open else cdf[0]
    top = 1.0 if upper_open else cdf[-1]
    mass = top - base
    if mass <= 0:
        raise validation.ValidationError("Geen kans binnen het bereik van de vraag.")

    def floor(f: float, loc: float) -> float:
        r = (f - base) / mass
        if lower_open and upper_open:
            return 0.988 * r + 0.01 * loc + 0.001
        if lower_open:
            return 0.989 * r + 0.01 * loc + 0.001
        if upper_open:
            return 0.989 * r + 0.01 * loc
        return 0.99 * r + 0.01 * loc

    cdf = [floor(f, i / (n - 1)) for i, f in enumerate(cdf)]

    # Begrens de stappen. De kans buiten de grenzen (cdf[0] en 1 - cdf[-1]) blijft staan.
    capped = _spill_to_neighbours([b - a for a, b in zip(cdf, cdf[1:])], max_pmf(n) * 0.95)

    out = [cdf[0]]
    for p in capped:
        out.append(out[-1] + p)
    return [round(v, 10) for v in out]


def percentiles_to_cdf(values: list[float], s: Scaling) -> list[float]:
    """Vijf percentielen (P5..P95) -> CDF van `s.cdf_size` punten."""
    validation.validate_percentiles(list(values))
    points = _anchor_points(list(values), s)
    n = s.cdf_size
    raw = [_interpolate(points, i / (n - 1)) for i in range(n)]
    for i in range(1, n):  # monotoon maken vóór standaardiseren
        raw[i] = max(raw[i], raw[i - 1])
    cdf = _standardize(raw, s)
    check_cdf(cdf, s)
    return cdf


def check_cdf(cdf: list[float], s: Scaling) -> None:
    """Laatste controle op de regels die Metaculus aan een CDF stelt."""
    n = len(cdf)
    if n != s.cdf_size:
        raise validation.ValidationError(f"CDF heeft {n} punten, verwacht {s.cdf_size}.")
    min_step = MIN_STEP_TOTAL / (n - 1)
    cap = max_pmf(n)
    for i, (a, b) in enumerate(zip(cdf, cdf[1:])):
        step = b - a
        if step < min_step - 1e-9:
            raise validation.ValidationError(f"CDF stijgt te weinig bij stap {i}: {step}.")
        if step > cap + 1e-9:
            raise validation.ValidationError(f"CDF stijgt te veel bij stap {i}: {step}.")
    if s.open_lower_bound:
        if cdf[0] < OPEN_BOUND_MIN_MASS - 1e-9:
            raise validation.ValidationError("Open ondergrens heeft te weinig kans eronder.")
    elif abs(cdf[0]) > 1e-9:
        raise validation.ValidationError("Gesloten ondergrens, maar CDF begint niet op 0.")
    if s.open_upper_bound:
        if cdf[-1] > 1 - OPEN_BOUND_MIN_MASS + 1e-9:
            raise validation.ValidationError("Open bovengrens heeft te weinig kans erboven.")
    elif abs(cdf[-1] - 1) > 1e-9:
        raise validation.ValidationError("Gesloten bovengrens, maar CDF eindigt niet op 1.")
