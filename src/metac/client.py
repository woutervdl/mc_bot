"""Client voor de Metaculus-API.

Ids: overal waar de bot een id noemt, is dat het *post-id*: het getal in de
URL `metaculus.com/questions/<post-id>/`. Een post bevat één vraag met een
eigen vraag-id; dat id is alleen nodig om een voorspelling te versturen en
zoekt de client zelf op.

Authenticatie: met METACULUS_TOKEN in de omgeving stuurt de client
`Authorization: Token <token>`. Zonder die variabele stuurt hij geen header;
dan moet een proxy (zoals de network secret in de Claude-cloudomgeving) hem
invoegen. Het token wordt nooit gelogd of in een foutmelding gezet.

Veiligheid: de client voorspelt alleen op vragen uit de toernooien in
MC_TOURNAMENTS (komma-gescheiden slugs of ids). Standaard is dat alleen het
oefentoernooi `bot-testing-area`, zodat een test nooit per ongeluk in een
echt toernooi belandt.
"""

from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Callable

from . import forecast, validation

DEFAULT_BASE_URL = "https://www.metaculus.com/api"
COMMENT_PATH = "comments/create/"
DEFAULT_TOURNAMENTS = ("bot-testing-area",)
PAGE_SIZE = 100
MAX_PAGES = 20
NO_CONNECTION = 599  # pseudo-status: verbinding verbroken of time-out
RETRY_STATUSES = {429, 500, 502, 503, 504, NO_CONNECTION}
RATE_LIMIT_FACTOR = 15  # bij 429: 30 s, dan 60 s (met retry_wait 2)
RATE_LIMIT_MAX_WAIT = 120.0

# (methode, url, headers, body) -> (status, body)
Transport = Callable[[str, str, dict, bytes | None], tuple[int, bytes]]


class MetaculusError(RuntimeError):
    """Een fout van of bij het praten met Metaculus."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class AuthError(MetaculusError):
    pass


class NotAllowedError(MetaculusError):
    """Inzending op een vraag buiten de toegestane toernooien."""


def configured_tournaments() -> tuple[str, ...]:
    raw = os.environ.get("MC_TOURNAMENTS", "")
    parts = tuple(p.strip() for p in raw.split(",") if p.strip())
    return parts or DEFAULT_TOURNAMENTS


def _urllib_transport(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
        return NO_CONNECTION, str(getattr(exc, "reason", exc)).encode()


class MetaculusClient:
    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        tournaments: tuple[str, ...] | None = None,
        transport: Transport | None = None,
        retry_wait: float = 2.0,
        sleep=time.sleep,
    ) -> None:
        self._token = token or os.environ.get("METACULUS_TOKEN") or None
        self.base_url = (base_url or os.environ.get("METACULUS_API_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.tournaments = tuple(tournaments) if tournaments else configured_tournaments()
        self._transport = transport or _urllib_transport
        self._retry_wait = retry_wait
        self._sleep = sleep

    # ---------- HTTP ----------

    def _request(self, method: str, path: str, params: dict | None = None, body=None):
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        headers = {"Accept": "application/json", "Accept-Language": "en", "User-Agent": "mc_bot/0.1"}
        if self._token:
            headers["Authorization"] = f"Token {self._token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        # Een opmerking kan zijn aangekomen terwijl het antwoord wegviel; opnieuw sturen geeft dan een dubbele.
        # Een voorspelling opnieuw sturen is onschuldig: die vervangt de vorige.
        resend_ok = path != COMMENT_PATH
        for attempt in range(3):
            status, raw = self._transport(method, url, headers, data)
            if status not in RETRY_STATUSES or attempt == 2 or (status == NO_CONNECTION and not resend_ok):
                break
            self._sleep(self._retry_delay(status, raw, attempt))

        text = raw.decode("utf-8", errors="replace") if raw else ""
        if status in (401, 403):
            raise AuthError(
                f"Metaculus weigert toegang ({status}): {text[:200].rstrip('.')}. "
                "Controleer het token: de header moet 'Authorization: Token <token>' zijn.",
                status,
            )
        if status == NO_CONNECTION:
            raise MetaculusError(f"{method} {path}: geen verbinding met Metaculus ({text[:200]}).", status)
        if status >= 400:
            raise MetaculusError(f"{method} {path} gaf {status}: {text[:500]}", status)
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    def _retry_delay(self, status: int, raw: bytes | None, attempt: int) -> float:
        """Wachttijd voor een nieuwe poging.

        Cloudflare (fout 1015) blokkeert bij een 429 zo'n minuut; een paar seconden wachten helpt dan niet.
        Noemt het antwoord zelf een wachttijd (`retry_after`), dan volgen we die, tot RATE_LIMIT_MAX_WAIT.
        """
        base = self._retry_wait * (2**attempt)
        if status != 429:
            return base
        try:
            hinted = float(json.loads(raw or b"{}").get("retry_after") or 0)
        except (ValueError, AttributeError, TypeError):
            hinted = 0.0
        return min(max(hinted, base * RATE_LIMIT_FACTOR), RATE_LIMIT_MAX_WAIT)

    # ---------- lezen ----------

    def me(self) -> dict:
        """Het account achter het token; handig om authenticatie te testen."""
        data = self._request("GET", "users/me/")
        return {"id": data.get("id"), "username": data.get("username"), "is_bot": data.get("is_bot")}

    def _post(self, post_id: int) -> dict:
        return self._request("GET", f"posts/{post_id}/")

    def open_questions(self, include_forecasted: bool = False) -> list[dict]:
        """Open vragen in de ingestelde toernooien, standaard alleen die nog
        geen voorspelling van dit account hebben."""
        results: list[dict] = []
        base_params: dict = {
            "tournaments": list(self.tournaments),
            "statuses": "open",
            "limit": PAGE_SIZE,
            "order_by": "scheduled_close_time",
        }
        if not include_forecasted:
            # De lijst bevat geen eigen voorspellingen (`my_forecasts` blijft leeg),
            # dus laat Metaculus zelf de vragen weglaten waarop dit account al
            # voorspeld heeft.
            base_params["not_forecaster_id"] = self.me()["id"]
        for page in range(MAX_PAGES):
            data = self._request(
                "GET",
                "posts/",
                params={**base_params, "offset": page * PAGE_SIZE},
            )
            posts = data.get("results", [])
            for post in posts:
                summary = summarize_post(post)
                if summary is None:
                    continue
                if summary["already_forecast"] and not include_forecasted:
                    continue
                results.append(summary)
            # Metaculus geeft ook bij een lege pagina nog een `next`-link terug;
            # alleen daarop vertrouwen bladert door tot de rate limit (429).
            if not posts or not data.get("next"):
                break
        return results

    def question(self, post_id: int) -> dict:
        """Alles wat de bot over één vraag moet weten."""
        post = self._post(post_id)
        detail = question_detail(post)
        if detail is None:
            raise MetaculusError(
                f"Post {post_id} is geen vraag of groepsvraag (conditioneel of notebook); "
                "die worden nog niet ondersteund."
            )
        return detail

    def my_results(self, since: str | None = None, limit: int = 20, pause: float = 1.5) -> list[dict]:
        """Uitgekomen vragen waarop dit account heeft voorspeld, met uitkomst en score.

        De lijst van `/posts/` bevat geen eigen voorspellingen en scores, dus per
        vraag is een detailverzoek nodig. Metaculus (Cloudflare) knijpt af na
        ongeveer tien snelle verzoeken; daarom wacht de client `pause` seconden
        tussen detailverzoeken en haalt hij er hooguit `limit` op."""
        params: dict = {
            "forecaster_id": self.me()["id"],
            "statuses": "resolved",
            "limit": min(max(limit, 1), PAGE_SIZE),
            "order_by": "-actual_resolve_time",
        }
        data = self._request("GET", "posts/", params=params)
        results: list[dict] = []
        for item in data.get("results", []):
            if "question" not in item or "group_of_questions" in item or "conditional" in item:
                continue
            resolved_at = (item.get("question") or {}).get("actual_resolve_time") or item.get("actual_resolve_time")
            if since and resolved_at and resolved_at[:10] < since:
                continue
            if results:
                time.sleep(pause)
            row = result_row(self._post(item["id"]))
            if row is not None:
                results.append(row)
        return results

    def backtest_questions(
        self, tournament: str, after: str = "2026-07-01", limit: int = 10, offset: int = 0
    ) -> list[dict]:
        """Uitgekomen enkele vragen uit een toernooi, zonder uitkomst, voor een backtest.

        `after`: alleen vragen die na deze datum openden, zodat de uitkomst na de
        kennisgrens van het model ligt. `as_of` is de peildatum: de dag waarop de
        vraag opende. Nieuws en bronnen van daarna zijn verboden terrein."""
        data = self._request(
            "GET",
            "posts/",
            params={
                "tournaments": tournament,
                "statuses": "resolved",
                "limit": PAGE_SIZE,
                "offset": offset,
                "order_by": "-actual_close_time",
            },
        )
        out: list[dict] = []
        for post in data.get("results", []):
            q = post.get("question")
            if not q or "group_of_questions" in post or "conditional" in post or "notebook" in post:
                continue
            opened = (q.get("open_time") or post.get("open_time") or "")[:10]
            if not opened or opened < after:
                continue
            out.append(
                {
                    "post_id": post["id"],
                    "title": q.get("title") or post.get("title"),
                    "type": q.get("type"),
                    "as_of": opened,
                    "closed": (q.get("actual_close_time") or post.get("actual_close_time") or "")[:10],
                }
            )
            if len(out) >= limit:
                break
        return out

    def _posts_opened_since(self, tournament: str, since: str, extra: dict | None = None) -> list[dict]:
        """Posts uit een toernooi die op of na `since` (ISO-datum of -tijd) openden, nieuwste eerst."""
        out: list[dict] = []
        params = {
            "tournaments": tournament,
            "statuses": ["open", "closed", "resolved"],
            "order_by": "-open_time",
            "limit": PAGE_SIZE,
            **(extra or {}),
        }
        for page in range(MAX_PAGES):
            data = self._request("GET", "posts/", params={**params, "offset": page * PAGE_SIZE})
            posts = data.get("results", [])
            for post in posts:
                opened = post.get("open_time") or (post.get("question") or {}).get("open_time") or ""
                if opened[: len(since)] < since:
                    return out
                # Aankondigingen (notebooks) staan ook in een toernooi, maar zijn geen gemiste vraag.
                if "question" in post or "group_of_questions" in post:
                    out.append(post)
            if not posts or not data.get("next"):
                break
        return out

    def coverage(self, tournament: str, since: str) -> dict:
        """Hoeveel vragen uit een toernooi sinds `since` openden, en op hoeveel de bot voorspelde.

        Toernooivragen staan soms maar drie uur open; dit laat zien hoeveel de geplande runs missen."""
        posts = self._posts_opened_since(tournament, since)
        mine = {p["id"] for p in self._posts_opened_since(tournament, since, {"forecaster_id": self.me()["id"]})}
        per_day: dict[str, dict] = {}
        windows: list[float] = []
        for post in posts:
            day = (post.get("open_time") or "")[:10]
            row = per_day.setdefault(day, {"opened": 0, "forecast": 0})
            row["opened"] += 1
            row["forecast"] += post["id"] in mine
            hours = _hours_between(post.get("open_time"), post.get("scheduled_close_time"))
            if hours is not None:
                windows.append(hours)
        total = len(posts)
        hit = sum(1 for p in posts if p["id"] in mine)
        return {
            "tournament": tournament,
            "since": since,
            "opened": total,
            "forecast": hit,
            "missed": total - hit,
            "coverage": round(hit / total, 3) if total else None,
            "last_opened": posts[0].get("open_time") if posts else None,
            "median_window_hours": round(sorted(windows)[len(windows) // 2], 1) if windows else None,
            "per_day": dict(sorted(per_day.items())),
        }

    def staff_comments(self, post_id: int, limit: int = 10) -> list[dict]:
        """Opmerkingen van Metaculus-medewerkers bij een vraag, nieuwste eerst.

        Bots mogen alleen opmerkingen van medewerkers (of hun eigen) lezen. Juist
        daar staan verduidelijkingen over hoe een vraag uitkomt."""
        data = self._request(
            "GET",
            "comments/",
            params={"post": post_id, "author_is_staff": "true", "limit": limit, "sort": "-created_at"},
        )
        return [
            {
                "date": (c.get("created_at") or "")[:10],
                "author": (c.get("author") or {}).get("username"),
                "text": c.get("text"),
            }
            for c in data.get("results", [])
            if not c.get("is_soft_deleted")
        ]

    def resolution(self, post_id: int, sub: str | None = None) -> dict:
        """Status, uitkomst en (bij continue vragen) de schaal van één vraag.
        Bij een groepsvraag geeft `sub` het label van de deelvraag."""
        post = self._post(post_id)
        if sub is not None:
            subs = {_sub_label(x): x for x in (post.get("group_of_questions") or {}).get("questions") or []}
            if sub not in subs:
                raise MetaculusError(f"Post {post_id} heeft geen deelvraag '{sub}'.")
            q = subs[sub]
        else:
            q = post.get("question")
        if not q:
            raise MetaculusError(f"Post {post_id} is geen enkele vraag; geef de deelvraag op.")
        info = {"post_id": post_id, "type": q.get("type"), "status": q.get("status"), "resolution": q.get("resolution")}
        info["scaling"] = scaling_of(q) if q.get("type") in ("numeric", "discrete", "date") else None
        return info

    # ---------- schrijven ----------

    def submit(self, post_id: int, payload: dict, comment: str, dry_run: bool = False) -> dict:
        """Dien een voorspelling in en plaats daarna de (privé) opmerking.

        Met dry_run haalt de client de vraag op en bouwt hij alles wat hij zou
        versturen, maar verstuurt hij niets."""
        comment = validation.check_comment(comment)
        post = self._post(post_id)
        q = post.get("question")
        is_group = "group_of_questions" in post and "conditional" not in post
        if not is_group and (not q or "conditional" in post):
            raise MetaculusError(f"Post {post_id} is geen vraag of groepsvraag; inzending niet ondersteund.")
        if not self.is_allowed(post):
            raise NotAllowedError(
                f"Post {post_id} valt buiten MC_TOURNAMENTS ({', '.join(self.tournaments)}). "
                "Niets verstuurd."
            )
        if is_group:
            bodies = group_forecast_bodies(post, payload)
            summary = {"post_id": post_id, "type": "group", "subquestions": len(bodies)}
        else:
            if q.get("status") != "open":
                raise MetaculusError(f"Vraag {post_id} is niet open (status: {q.get('status')}).")
            bodies = [forecast_body(q, payload)]
            summary = {"post_id": post_id, "question_id": q["id"], "type": q.get("type")}
        comment_body = {
            "on_post": post_id,
            "text": comment,
            "is_private": True,
            "included_forecast": True,
        }
        if dry_run:
            shown = [_short(b) for b in bodies]
            return {
                **summary,
                "dry_run": True,
                "forecast": shown[0] if not is_group else shown,
                "comment_words": len(comment.split()),
            }

        self._request("POST", "questions/forecast/", body=bodies)
        try:
            self._request("POST", COMMENT_PATH, body=comment_body)
        except MetaculusError as exc:
            raise MetaculusError(
                f"Voorspelling op {post_id} is ingediend, maar de opmerking niet: {exc}. "
                "Plaats de opmerking opnieuw.",
                exc.status,
            ) from exc
        return {**summary, "submitted": True}

    def is_allowed(self, post: dict) -> bool:
        allowed = {str(t).lower() for t in self.tournaments}
        return bool(allowed & post_projects(post))


# ---------- vertalen van API-JSON ----------


TEXT_FIELDS = ("description", "resolution_criteria", "fine_print")
_TAG = re.compile(r"</?(?:u|b|i|em|strong|span|div|p|br|sup|sub)\b[^>]*>", re.IGNORECASE)


def clean_text(text: str | None) -> str | None:
    """Vraagtekst zonder opmaakruis: HTML-entiteiten, opmaaktags, `\\$` en lege regels.

    Scheelt tokens in elke stap die de vraag leest. Links en tabellen blijven staan."""
    if text is None:
        return None
    text = html.unescape(_TAG.sub("", text)).replace("\u00a0", " ")
    text = text.replace("\\$", "$")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _text_fields(src: dict) -> dict:
    """De drie tekstvelden, opgeschoond, plus welke ervan Metaculus verbergt (null geeft)."""
    out = {name: clean_text(src.get(name)) for name in TEXT_FIELDS}
    hidden = [name for name in ("description", "resolution_criteria") if out[name] is None]
    if hidden:
        out["hidden_fields"] = hidden
    return out


def _parse_time(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _hours_between(start: str | None, end: str | None) -> float | None:
    a, b = _parse_time(start), _parse_time(end)
    if a is None or b is None:
        return None
    return (b - a).total_seconds() / 3600


def closing_within(summaries: list[dict], hours: float, now: datetime | None = None) -> list[dict]:
    """Alleen vragen die binnen `hours` uur sluiten (voor wie maar een paar uur open staat)."""
    now = now or datetime.now(timezone.utc)
    out = []
    for item in summaries:
        close = _parse_time(item.get("scheduled_close_time"))
        if close is not None and (close - now).total_seconds() <= hours * 3600:
            out.append(item)
    return out


def post_projects(post: dict) -> set[str]:
    """Slugs en ids van de toernooien en reeksen waar een post in zit."""
    projects = post.get("projects") or {}
    found: set[str] = set()
    for key in ("tournament", "question_series"):
        for p in projects.get(key) or []:
            for field in ("slug", "id"):
                if p.get(field) is not None:
                    found.add(str(p[field]).lower())
    default = projects.get("default_project") or {}
    for field in ("slug", "id"):
        if default.get(field) is not None:
            found.add(str(default[field]).lower())
    return found


def _already_forecast(q: dict) -> bool:
    latest = (q.get("my_forecasts") or {}).get("latest")
    return bool(latest) and not latest.get("end_time")


def _sub_label(q: dict) -> str:
    return (q.get("label") or q.get("title") or str(q.get("id"))).strip()


def _open_subquestions(post: dict) -> list[dict]:
    return [q for q in (post.get("group_of_questions") or {}).get("questions") or [] if q.get("status") == "open"]


def summarize_group(post: dict) -> dict | None:
    """Samenvatting van een groepsvraag; None als er geen open deelvraag is."""
    subs = (post.get("group_of_questions") or {}).get("questions") or []
    open_subs = [q for q in subs if q.get("status") == "open"]
    if not subs:
        return None
    closes = sorted(q["scheduled_close_time"] for q in open_subs if q.get("scheduled_close_time"))
    return {
        "post_id": post["id"],
        "question_id": None,
        "title": post.get("title"),
        "type": "group",
        "subquestion_type": subs[0].get("type"),
        "subquestions": len(open_subs),
        "scheduled_close_time": closes[0] if closes else None,
        "already_forecast": bool(open_subs) and all(_already_forecast(q) for q in open_subs),
        "url": f"https://www.metaculus.com/questions/{post['id']}/",
    }


def _type_details(q: dict) -> dict:
    out: dict = {}
    if q.get("type") == "multiple_choice":
        out["options"] = q.get("options")
    if q.get("type") in ("numeric", "discrete", "date"):
        sc = q.get("scaling") or {}
        out["scaling"] = {
            "range_min": sc.get("range_min"),
            "range_max": sc.get("range_max"),
            "zero_point": sc.get("zero_point"),
            "open_lower_bound": q.get("open_lower_bound"),
            "open_upper_bound": q.get("open_upper_bound"),
        }
    return out


def group_detail(post: dict) -> dict | None:
    base = summarize_group(post)
    if base is None:
        return None
    g = post["group_of_questions"]
    subs = []
    for q in g.get("questions") or []:
        subs.append(
            {
                "label": _sub_label(q),
                "question_id": q.get("id"),
                "type": q.get("type"),
                "status": q.get("status"),
                "scheduled_close_time": q.get("scheduled_close_time"),
                "scheduled_resolve_time": q.get("scheduled_resolve_time"),
                **_type_details(q),
            }
        )
    return {
        **base,
        **_text_fields(g),
        "group_variable": g.get("group_variable"),
        "tournaments": sorted(post_projects(post)),
        "subquestions": subs,
    }


def summarize_post(post: dict) -> dict | None:
    """Korte samenvatting voor `metac open`; None voor posts die we overslaan."""
    if "group_of_questions" in post and "conditional" not in post:
        return summarize_group(post)
    q = post.get("question")
    if not q or "group_of_questions" in post or "conditional" in post or "notebook" in post:
        return None
    return {
        "post_id": post["id"],
        "question_id": q["id"],
        "title": q.get("title") or post.get("title"),
        "type": q.get("type"),
        "scheduled_close_time": q.get("scheduled_close_time"),
        "already_forecast": _already_forecast(q),
        "url": f"https://www.metaculus.com/questions/{post['id']}/",
    }


def question_detail(post: dict) -> dict | None:
    if "group_of_questions" in post:
        return group_detail(post)
    base = summarize_post(post)
    if base is None:
        return None
    q = post["question"]
    detail = {
        **base,
        "status": q.get("status"),
        **_text_fields(q),
        "unit": q.get("unit"),
        "open_time": q.get("open_time"),
        "scheduled_resolve_time": q.get("scheduled_resolve_time"),
        "forecasters": post.get("nr_forecasters"),
        "tournaments": sorted(post_projects(post)),
        **_type_details(q),
    }
    return detail


def _my_last_forecast(q: dict) -> dict | None:
    """Laatste eigen voorspelling in leesbare vorm (kans op JA, of per optie)."""
    mf = q.get("my_forecasts") or {}
    latest = mf.get("latest") or ((mf.get("history") or [None])[-1])
    if not latest:
        return None
    values = latest.get("forecast_values")
    qtype = q.get("type")
    if qtype == "binary" and values and len(values) == 2:
        return {"probability_yes": values[1]}
    if qtype == "multiple_choice" and values:
        return dict(zip(q.get("options") or [], values))
    if latest.get("centers"):
        return {"median": latest["centers"][0]}
    return None


def result_row(post: dict) -> dict | None:
    """Uitkomst en eigen score van één uitgekomen vraag; None als er niets te melden is."""
    q = post.get("question")
    if not q or "group_of_questions" in post or "conditional" in post:
        return None
    score_data = (q.get("my_forecasts") or {}).get("score_data") or {}
    scores = {k: v for k, v in score_data.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    return {
        "post_id": post["id"],
        "title": q.get("title") or post.get("title"),
        "type": q.get("type"),
        "resolved_at": q.get("actual_resolve_time"),
        "resolution": q.get("resolution"),
        "my_forecast": _my_last_forecast(q),
        "scores": scores,
        "url": f"https://www.metaculus.com/questions/{post['id']}/",
    }


def scaling_of(q: dict) -> forecast.Scaling:
    sc = q.get("scaling") or {}
    count = sc.get("inbound_outcome_count")
    return forecast.Scaling(
        range_min=float(sc["range_min"]),
        range_max=float(sc["range_max"]),
        zero_point=None if sc.get("zero_point") is None else float(sc["zero_point"]),
        open_lower_bound=bool(q.get("open_lower_bound")),
        open_upper_bound=bool(q.get("open_upper_bound")),
        cdf_size=int(count) + 1 if count else forecast.DEFAULT_CDF_SIZE,
    )


def forecast_body(q: dict, payload: dict) -> dict:
    """Vertaal een payload naar één element voor POST /questions/forecast/."""
    qtype = q.get("type")
    kind = payload.get("type")
    body: dict = {"question": q["id"], "source": "api"}
    if qtype == "binary":
        if kind != "binary":
            raise validation.ValidationError(f"Binaire vraag, maar voorspelling is '{kind}'. Gebruik --binary.")
        body["probability_yes"] = validation.clamp_binary(payload["probability"])
    elif qtype in ("numeric", "discrete", "date"):
        if kind != "percentiles":
            raise validation.ValidationError(f"Vraagtype {qtype}, maar voorspelling is '{kind}'. Gebruik --percentiles.")
        body["continuous_cdf"] = forecast.percentiles_to_cdf(payload["values"], scaling_of(q))
    elif qtype == "multiple_choice":
        if kind != "options":
            raise validation.ValidationError(f"Meerkeuzevraag, maar voorspelling is '{kind}'. Gebruik --options.")
        expected = list(q.get("options") or [])
        given = payload["probabilities"]
        if set(given) != set(expected):
            raise validation.ValidationError(
                f"Opties kloppen niet. Verwacht precies: {expected}. Kreeg: {sorted(given)}."
            )
        body["probability_yes_per_category"] = validation.normalize_options(dict(given))
    else:
        raise validation.ValidationError(f"Vraagtype '{qtype}' wordt niet ondersteund.")
    return body


def group_forecast_bodies(post: dict, payload: dict) -> list[dict]:
    """Eén forecast-body per open deelvraag van een groepsvraag.

    payload: {"type": "group", "forecasts": {label: payload}}. Elke open deelvraag
    moet een voorspelling krijgen (een gemiste deelvraag kost in het toernooi
    punten), en er mag niets bij zitten voor een gesloten of onbekende deelvraag."""
    if payload.get("type") != "group":
        raise validation.ValidationError("Dit is een groepsvraag. Gebruik --group-file met een voorspelling per deelvraag.")
    given: dict = payload["forecasts"]
    open_subs = {_sub_label(q): q for q in _open_subquestions(post)}
    if not open_subs:
        raise MetaculusError(f"Groepsvraag {post['id']} heeft geen open deelvragen.")
    missing = sorted(set(open_subs) - set(given))
    extra = sorted(set(given) - set(open_subs))
    if missing or extra:
        raise validation.ValidationError(
            f"Deelvragen kloppen niet. Open deelvragen: {sorted(open_subs)}. "
            f"Ontbreekt: {missing or 'niets'}. Onbekend of gesloten: {extra or 'niets'}."
        )
    return [forecast_body(open_subs[label], given[label]) for label in open_subs]


def _short(body: dict) -> dict:
    """Leesbare versie van een forecast-body (een CDF van 201 getallen is te lang)."""
    out = dict(body)
    cdf = out.get("continuous_cdf")
    if cdf:
        out["continuous_cdf"] = f"{len(cdf)} punten, {cdf[0]:.4f} .. {cdf[-1]:.4f}"
    return out
