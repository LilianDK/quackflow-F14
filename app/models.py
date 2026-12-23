"""Datenmodelle der API (werden von FastAPI automatisch geprüft)."""
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from regex_extract import compile_pattern
from value_types import with_scope

VariableType = Literal["text", "alnum", "number", "date", "boolean"]
Scope = Literal["once", "multi", "row"]  # einmal, mehrfach (gilt für alle Positionen), je Position
Method = Literal["auto", "ki", "regex"]  # Automatisch, nur KI, Keine KI


class Variable(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    type: VariableType = "text"
    regex: str = ""
    scope: Scope = "once"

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
    prompt: str = Field(max_length=20000)


class ExportRequest(BaseModel):
    variables: list[Variable]
    results: list[dict]
