"""Client voor de Metaculus-API.

Wordt in fase 1 ingevuld zodra er een bot-token is. Het token komt alleen uit
de omgevingsvariabele METACULUS_TOKEN en wordt nooit gelogd."""

from __future__ import annotations

import os


class MissingTokenError(RuntimeError):
    pass


class MetaculusClient:
    def __init__(self, token: str | None = None) -> None:
        self._token = token or os.environ.get("METACULUS_TOKEN")
        if not self._token:
            raise MissingTokenError("METACULUS_TOKEN ontbreekt.")

    def open_questions(self) -> list[dict]:
        raise NotImplementedError("Fase 1: open vragen ophalen.")

    def question(self, question_id: int) -> dict:
        raise NotImplementedError("Fase 1: vraag ophalen.")

    def submit(self, question_id: int, payload: dict, comment: str) -> None:
        raise NotImplementedError("Fase 1: voorspelling en opmerking indienen.")
