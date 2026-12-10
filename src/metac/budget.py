"""Hoeveel vragen mag deze run verwerken?

Fase 1: een vast maximum uit de omgeving. In fase 2 meten we wat een vraag
aan limiet kost en wordt dit een echte schatting."""

from __future__ import annotations

import os

DEFAULT_MAX_PER_RUN = 4


def questions_allowed() -> int:
    raw = os.environ.get("MC_MAX_QUESTIONS_PER_RUN", str(DEFAULT_MAX_PER_RUN))
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_PER_RUN
    return max(value, 0)
