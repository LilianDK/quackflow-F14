"""Datenmodelle der API (werden von FastAPI automatisch geprüft)."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from regex_extract import compile_pattern

VariableType = Literal["text", "alnum", "number", "date", "boolean"]
Method = Literal["auto", "ki", "regex"]  # Automatisch, nur KI, Keine KI


class Variable(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    type: VariableType = "text"
    regex: str = ""
    per_row: bool = False  # Je Position: eigener Wert für jede Tabellenzeile des Dokuments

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
    prompt: str = Field(max_length=20000)
    free_format: bool = False  # Antwortformat steht im System-Prompt statt in den Variablen


class ExportRequest(BaseModel):
    variables: list[Variable]
    results: list[dict]


class LLMSettingsIn(BaseModel):
    base_url: str = Field(min_length=1, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_key: str | None = None   # None = gespeicherten Schlüssel behalten, "" = Schlüssel löschen
    json_mode: bool = True
    verify_ssl: bool = True

    @field_validator("base_url")
    @classmethod
    def check_url(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not re.match(r"^https?://[^\s/]+", v):
            raise ValueError("Adresse muss mit http:// oder https:// beginnen.")
        return v

    @field_validator("model")
    @classmethod
    def strip_model(cls, v: str) -> str:
        return v.strip()
