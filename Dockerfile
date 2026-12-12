# Ontwikkelomgeving voor mc_bot: Python, de metac-CLI, de MCP-server en pytest.
# Bouwen:  docker build -t mc_bot-dev .
# Tests:   docker run --rm mc_bot-dev
# CLI:     docker run --rm --env-file .env mc_bot-dev metac whoami
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Geen root in de container.
RUN useradd --create-home --uid 1000 dev
WORKDIR /app

# Eerst alleen de metadata, zodat de afhankelijkheden in een eigen laag gecachet worden.
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install -e ".[dev]"

COPY . .
RUN chown -R dev:dev /app
USER dev

CMD ["pytest", "-q"]
