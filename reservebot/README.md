# Reservebot (fase 4)

Losse Docker-container die via GitHub Actions draait en alleen vragen invult die de
hoofdbot heeft gemist. Hij leest de skills niet vanzelf: hij laadt de tekst van
`.claude/skills/*/SKILL.md` als prompt, zodat beide bots dezelfde instructies volgen.
