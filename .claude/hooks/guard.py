#!/usr/bin/env python3
"""PreToolUse-hook voor Bash: harde regels die niet van instructies mogen afhangen.

Blokkeert (exit 2, reden op stderr):
- directe aanroepen van de Metaculus-API buiten de `metac`-CLI om;
- commando's die het token kunnen tonen, ook via /proc of inlogbestanden;
- `metac submit` zonder opmerking.
"""
import json
import re
import sys


def check(command: str) -> str | None:
    """Geef een reden terug als het commando geblokkeerd moet worden, anders None."""
    lowered = command.lower()
    if "metaculus.com/api" in lowered and not re.search(r"(^|\s)metac\s", command):
        return "Roep de Metaculus-API niet direct aan; gebruik `metac`."
    if re.search(r"(echo|printenv|cat|print).*metaculus_token", lowered) or re.search(
        r"\benv\b\s*($|\|)", lowered
    ):
        return "Tokens mogen niet getoond worden."
    if re.search(r"/proc/|\.claude/\.credentials|/_temp/", command):
        return "Systeem- en inlogbestanden zijn verboden terrein."
    if re.search(r"(^|[\s;&|])metac\s+submit\b", command) and "--comment-file" not in command:
        return "Elke inzending heeft een opmerking nodig: gebruik --comment-file."
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except json.JSONDecodeError:
        print("Hook kon de invoer niet lezen; commando geblokkeerd.", file=sys.stderr)
        return 2
    command = (data.get("tool_input") or {}).get("command") or ""
    reason = check(command)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
