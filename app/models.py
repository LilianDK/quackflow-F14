"""Datenmodelle der API (werden von FastAPI automatisch geprüft)."""
import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from regex_extract import compile_pattern
from value_types import with_scope

VariableType = Literal["text", "alnum", "number", "date", "boolean"]
Scope = Literal["once", "multi", "row"]  # einmal, mehrfach (gilt für alle Positionen), je Position
Method = Literal["auto", "ki", "regex"]  # Automatisch, nur KI, Keine KI


class Variable(BaseModel):
    name: str = Field(min_length=1, max_length=100)  # Name der Variable, zugleich Spaltenüberschrift
    description: str = ""  # Hinweis für die KI, was gesucht ist
    type: VariableType = "text"  # Typ des Werts, siehe TYPE_HINTS
    regex: str = ""  # regulärer Ausdruck für die Suche, leer = ohne
    scope: Scope = "once"  # wie oft der Wert im Dokument vorkommt

    @model_validator(mode="before")
    @classmethod
    def accept_per_row(cls, data):
        return with_scope(data) if isinstance(data, dict) else data

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("regex")
    @classmethod
    def check_regex(cls, v: str) -> str:
        v = (v or "").strip()
        if v:
            try:
                compile_pattern(v)
            except re.error as exc:
                raise ValueError(f"Ungültiger regulärer Ausdruck: {exc}")
        return v


class SystemPrompt(BaseModel):
    prompt: str = Field(max_length=20000)  # Text des System-Prompts, leer = Standard


def _text(max_length: int, min_length: int = 0):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


class NewVersion(BaseModel):
    """Variablen und System-Prompt nimmt das Backend aus den aktuellen Einstellungen des Browsers."""
    creator: _text(80, 1)  # wer die Version angelegt hat
    llm: _text(100, 1)  # Sprachmodell, mit dem die Version erprobt ist
    note: _text(200) = ""  # Notiz zur Version


class NewProfile(BaseModel):
    customer: _text(80) = ""  # Kunde, für den das Profil gilt
    name: _text(80, 1)  # Name des Profils, je Kunde eindeutig
    description: _text(200) = ""  # Kurzbeschreibung
    creator: _text(80, 1)  # wer die Version angelegt hat
    llm: _text(100, 1)  # Sprachmodell, mit dem die Version erprobt ist


class Archived(BaseModel):
    archived: bool  # true = archivieren, false = wiederherstellen


class ExportRequest(BaseModel):
    variables: list[Variable]  # Variablen, zugleich Spalten der Tabelle
    results: list[dict]  # ausgelesene Werte je Dokument
