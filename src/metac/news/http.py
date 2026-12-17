"""Gedeeld HTTP-transport voor nieuwsbronnen, plus herpogingslogica.

Elke bron krijgt een `transport(url, headers) -> (status, body)`. Tests geven een
nep-transport mee; zonder transport gebruikt een bron `urllib_transport` hieronder.
Die wordt bij elke aanroep opgezocht (niet bij import), zodat de testfixture hem
op één plek kan blokkeren.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from typing import Callable, Iterable

RETRYABLE = -1  # pseudo-status voor een verbroken verbinding of time-out
USER_AGENT = "mc_bot/0.1"


def urllib_transport(url: str, headers: dict) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
        # Drukke diensten verbreken soms de verbinding in plaats van 429 te sturen.
        reason = getattr(exc, "reason", exc)
        return RETRYABLE, str(reason).encode()


def default_transport(url: str, headers: dict) -> tuple[int, bytes]:
    return urllib_transport(url, headers)


def get_with_retries(
    fetch: Callable[[], tuple[int, bytes]],
    is_busy: Callable[[int, str], bool],
    waits: Iterable[float],
    sleep: Callable[[float], None],
) -> tuple[int, str, int]:
    """Roep `fetch` aan tot het antwoord niet meer 'bezet' is of de wachttijden op zijn.
    Geeft (status, tekst, aantal pogingen) terug; de aanroeper beslist wat een
    blijvend bezet antwoord betekent."""
    remaining = iter(waits)
    tries = 0
    while True:
        status, raw = fetch()
        tries += 1
        text = raw.decode("utf-8", errors="replace").strip() if raw else ""
        if not is_busy(status, text):
            return status, text, tries
        wait = next(remaining, None)
        if wait is None:
            return status, text, tries
        sleep(wait)
