import asyncio

import pytest

pytest.importorskip("mcp")

from metac import mcp_server  # noqa: E402
from metac.client import MetaculusClient  # noqa: E402

from conftest import make_post  # noqa: E402

COMMENT = "This forecast rests on a base rate and recent news. " * 6


def test_tools_are_registered():
    tools = asyncio.run(mcp_server.build_server().list_tools())
    assert {t.name for t in tools} == {"budget", "open_questions", "get_question", "search_news", "staff_comments", "my_results", "submit_forecast"}


def test_submit_tool_goes_through_client_rules(fake, monkeypatch):
    monkeypatch.setattr(mcp_server, "_client", lambda: MetaculusClient(transport=fake, retry_wait=0))
    fake.add("GET", "/posts/101/", make_post(101, 201))
    server = mcp_server.build_server()
    result = asyncio.run(
        server.call_tool("submit_forecast", {"post_id": 101, "comment": COMMENT, "probability": 0.99, "preview": True})
    )
    assert not result.is_error
    assert fake.posted("/questions/forecast/") == []
    assert "0.98" in str(result.content)
