"""Harde regels voor voorspellingen. Deze code is de laatste verdedigingslinie:
wat hier wordt afgedwongen, hoeft geen enkele prompt te onthouden."""

from __future__ import annotations

BINARY_MIN = 0.02
BINARY_MAX = 0.98
OPTION_MIN = 0.01
COMMENT_MIN_WORDS = 40


class ValidationError(ValueError):
    """Een voorspelling of opmerking die niet ingediend mag worden."""


def clamp_binary(p: float) -> float:
    """Begrens een binaire kans op [2%, 98%]."""
    if not 0.0 <= p <= 1.0:
        raise ValidationError(f"Kans {p} ligt niet tussen 0 en 1.")
    return min(max(p, BINARY_MIN), BINARY_MAX)


def validate_percentiles(values: list[float]) -> list[float]:
    """Controleer P5, P25, P50, P75, P95: vijf getallen, strikt oplopend."""
    if len(values) != 5:
        raise ValidationError(f"Verwacht 5 percentielen, kreeg {len(values)}.")
    if any(b <= a for a, b in zip(values, values[1:])):
        raise ValidationError(f"Percentielen moeten strikt oplopen: {values}.")
    return values


def normalize_options(probs: dict[str, float]) -> dict[str, float]:
    """Geef elke optie minstens 1% en laat het totaal 1 zijn."""
    if len(probs) < 2:
        raise ValidationError("Een meerkeuzevraag heeft minstens twee opties.")
    if any(p < 0 for p in probs.values()):
        raise ValidationError("Kansen mogen niet negatief zijn.")
    total = sum(probs.values())
    if total <= 0:
        raise ValidationError("De kansen tellen op tot nul.")
    scaled = {k: v / total for k, v in probs.items()}
    floored = {k: max(v, OPTION_MIN) for k, v in scaled.items()}
    total = sum(floored.values())
    return {k: v / total for k, v in floored.items()}


def check_comment(text: str) -> str:
    """Een opmerking is verplicht en moet iets zeggen."""
    words = len(text.split())
    if words < COMMENT_MIN_WORDS:
        raise ValidationError(
            f"Opmerking heeft {words} woorden; minimaal {COMMENT_MIN_WORDS} nodig."
        )
    return text.strip()
