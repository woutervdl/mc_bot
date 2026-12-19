# Reservebot: vult open Metaculus-vragen in die de hoofdbot heeft laten liggen.
# Bouwen (vanuit de hoofdmap van de repo):  docker build -f reservebot/Dockerfile -t mc_bot-reserve .
# Droog draaien:  docker run --rm -e METACULUS_TOKEN mc_bot-reserve --dry-run
# Echt draaien:   docker run --rm -e METACULUS_TOKEN -e ANTHROPIC_API_KEY -e MC_TOURNAMENTS \
#                   -v "$PWD/out:/out" mc_bot-reserve
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd --create-home --uid 1000 bot
WORKDIR /app

# Alleen wat de bot nodig heeft: het pakket en de skills (die zijn zijn prompt).
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[reserve]"
COPY .claude/skills ./.claude/skills

RUN mkdir /out && chown bot:bot /out
USER bot

ENTRYPOINT ["metac-reserve", "--repo", "/app", "--journal", "/out/reservebot.jsonl"]
