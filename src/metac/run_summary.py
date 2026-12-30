"""Samenvatting van een Claude-run in GitHub Actions, zonder de volledige uitvoer.

Leest het uitvoerbestand van claude-code-action (een JSON-lijst met berichten) en geeft
Markdown terug voor de samenvatting van de Actions-run: beurten, duur, tokens, welke
`metac`-commando's draaiden en het slotbericht van Claude. Alles wat op een token lijkt,
wordt gemaskeerd. Het dollarbedrag is de omgerekende API-prijs, geen echte kosten bij een abonnement."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

_SECRET = re.compile(
    r"sk-ant-[A-Za-z0-9_-]{10,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|\b[0-9a-f]{40}\b"
)


def _mask(text: str) -> str:
    return _SECRET.sub("***", text)


def _denials(result: dict) -> str:
    """Aantal geweigerde tools, met de namen erbij. Claude Code geeft een lijst; ouder: een aantal."""
    denied = result.get("permission_denials")
    if denied is None:
        return str(result.get("permission_denials_count", "?"))
    names = sorted({str(d.get("tool_name", "?")) for d in denied})
    return f"{len(denied)} ({', '.join(names)})" if denied else "0"


def summarize(messages: list[dict], max_text: int = 1500) -> str:
    result = next((m for m in reversed(messages) if m.get("type") == "result"), {})
    usage = result.get("usage") or {}
    commands: list[str] = []
    tools: dict[str, int] = {}
    for m in messages:
        if m.get("type") != "assistant":
            continue
        for block in (m.get("message") or {}).get("content") or []:
            if block.get("type") != "tool_use":
                continue
            name = block.get("name", "?")
            tools[name] = tools.get(name, 0) + 1
            if name == "Bash":
                commands.append(str((block.get("input") or {}).get("command", ""))[:160])
    lines = [
        "## Claude-run",
        f"- Beurten: {result.get('num_turns', '?')}, duur: {round((result.get('duration_ms') or 0) / 1000)} s",
        "- Tokens: invoer {i}, uitvoer {o}, cache gelezen {cr}, cache geschreven {cw}".format(
            i=usage.get("input_tokens", "?"),
            o=usage.get("output_tokens", "?"),
            cr=usage.get("cache_read_input_tokens", "?"),
            cw=usage.get("cache_creation_input_tokens", "?"),
        ),
        f"- Omgerekende API-prijs (geen echte kosten bij een abonnement): ${result.get('total_cost_usd', 0):.2f}",
        f"- Geweigerde tools: {_denials(result)}",
        "- Tools: " + (", ".join(f"{k} {v}x" for k, v in sorted(tools.items())) or "geen"),
        "",
        "### Commando's",
    ]
    models = [
        f"- {name}: invoer {u.get('inputTokens', 0)}, uitvoer {u.get('outputTokens', 0)}, cache gelezen "
        f"{u.get('cacheReadInputTokens', 0)}, cache geschreven {u.get('cacheCreationInputTokens', 0)}, "
        f"${u.get('costUSD', 0):.2f}"
        for name, u in sorted((result.get("modelUsage") or {}).items())
    ]
    if models:
        lines[-2:-2] = ["", "### Per model", *models]
    lines += [f"- `{_mask(c)}`" for c in commands] or ["- geen"]
    final = str(result.get("result") or "").strip()
    if final:
        lines += ["", "### Slotbericht", "", _mask(final[:max_text])]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if not args or not Path(args[0]).exists():
        print("Geen uitvoerbestand van Claude gevonden.")
        return 0
    data = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    print(summarize(data if isinstance(data, list) else [data]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
