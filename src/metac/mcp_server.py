"""MCP-server: een dunne laag over MetaculusClient, met dezelfde regels als de CLI.

Starten: `metac-mcp` (stdio). Vereist de extra `mcp`: pip install -e ".[mcp]".
Alle validatie zit in `forecast`, `validation` en de client; deze laag vertaalt
alleen tool-aanroepen naar die functies.
"""

from __future__ import annotations

from . import budget, forecast, news
from .client import MetaculusClient

INSTRUCTIONS = (
    "Tools voor Metaculus-vragen. Ids zijn post-ids (het getal in metaculus.com/questions/<id>/). "
    "Elke inzending heeft een Engelse opmerking van minstens 40 woorden nodig die de echte redenering "
    "weergeeft. Binaire kansen worden begrensd op 2%-98%."
)


def _client() -> MetaculusClient:
    return MetaculusClient()


def tool_budget() -> int:
    """Hoeveel vragen deze run hooguit mag verwerken."""
    return budget.questions_allowed()


def tool_open_questions(include_forecasted: bool = False) -> list[dict]:
    """Open vragen in de ingestelde toernooien, standaard zonder de al voorspelde."""
    return _client().open_questions(include_forecasted=include_forecasted)


def tool_get_question(post_id: int) -> dict:
    """Volledige tekst en metadata van één vraag."""
    return _client().question(post_id)


def tool_staff_comments(post_id: int, limit: int = 10) -> list[dict]:
    """Opmerkingen van Metaculus-medewerkers bij een vraag: verduidelijkingen over de resolutie."""
    return _client().staff_comments(post_id, limit=limit)


def tool_search_news(query: str, days: int = 30, limit: int = 10) -> list[dict]:
    """Recente nieuwsartikelen (kop, url, datum, bron) uit de ingestelde nieuwsbron.
    Open een artikel zelf voordat je het als bron noemt."""
    return [a.to_dict() for a in news.search(query, days=days, limit=limit)]


def tool_my_results(since: str | None = None, limit: int = 20) -> list[dict]:
    """Uitgekomen vragen waarop de bot voorspelde, met uitkomst en score.
    since: alleen vragen uitgekomen op of na deze datum (JJJJ-MM-DD)."""
    return _client().my_results(since=since, limit=limit)


def tool_submit_forecast(
    post_id: int,
    comment: str,
    probability: float | None = None,
    percentiles: list[float] | None = None,
    options: dict[str, float] | None = None,
    group: dict[str, dict] | None = None,
    preview: bool = False,
) -> dict:
    """Dien een voorspelling met opmerking in. Geef precies één van:
    probability (binair), percentiles ([P5, P25, P50, P75, P95]), options ({optie: kans})
    of group ({deelvraag: {"binary": p} | {"percentiles": [...]} | {"options": {...}}}) bij een groepsvraag.
    Met preview=True wordt alles opgebouwd maar niets verstuurd."""
    if group is not None:
        if any(x is not None for x in (probability, percentiles, options)):
            raise ValueError("Geef group óf probability/percentiles/options, niet beide.")
        payload = forecast.build_group_payload(group)
    else:
        payload = forecast.build_payload(binary=probability, percentiles=percentiles, options=options)
    return _client().submit(post_id, payload, comment, dry_run=preview)


def build_server():
    from mcp.server import MCPServer

    server = MCPServer(name="metac", instructions=INSTRUCTIONS)
    server.tool(name="budget")(tool_budget)
    server.tool(name="open_questions")(tool_open_questions)
    server.tool(name="get_question")(tool_get_question)
    server.tool(name="staff_comments")(tool_staff_comments)
    server.tool(name="search_news")(tool_search_news)
    server.tool(name="my_results")(tool_my_results)
    server.tool(name="submit_forecast")(tool_submit_forecast)
    return server


def main() -> None:
    build_server().run("stdio")


if __name__ == "__main__":
    main()
