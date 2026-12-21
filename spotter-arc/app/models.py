"""Datenmodelle der API."""
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Status(str, Enum):
    entdeckt = "entdeckt"
    evaluierung = "evaluierung"
    bid = "bid"
    no_bid = "no_bid"


class Phase(str, Enum):
    """Teamphasen nach Tuckman."""
    forming = "forming"
    storming = "storming"
    norming = "norming"
    performing = "performing"


class TenderIn(BaseModel):
    """Eingaben zu einer Ausschreibung."""
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=300)
    client: str = Field("", max_length=200)
    source: str = Field("", max_length=200)
    url: str = Field("", max_length=2000)
    status: Status = Status.entdeckt
    phase: Phase = Phase.forming
    deadline: date | None = None
    discovered: date = Field(default_factory=date.today)
    volume_eur: float | None = Field(None, ge=0, allow_inf_nan=False)
    owner: str = Field("", max_length=200)
    notes: str = Field("", max_length=10000)

    custom: dict[str, str | float | bool | None] = Field(default_factory=dict)   # Feld-ID -> Wert

    @field_validator("url")
    @classmethod
    def only_web_links(cls, value: str) -> str:
        if value and not value.lower().startswith(("http://", "https://")):
            raise ValueError("Der Link muss mit http:// oder https:// beginnen.")
        return value


class Tender(TenderIn):
    id: str
    example: bool = False   # erfundener Beispieleintrag


class FieldChange(BaseModel):
    """Änderbare Angaben eines eigenen Feldes. Der Typ steht nach dem Anlegen fest."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    options: list[str] = Field(default_factory=list, max_length=50)   # nur für den Typ „Auswahl“
    in_table: bool = True

    @field_validator("options")
    @classmethod
    def clean_options(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(o.strip() for o in value if o.strip()))


class CustomFieldIn(FieldChange):
    type: Literal["text", "number", "date", "boolean", "select"] = "text"

    @model_validator(mode="after")
    def select_needs_options(self):
        if self.type == "select" and not self.options:
            raise ValueError("Eine Auswahl braucht mindestens eine Option.")
        return self


class CustomField(CustomFieldIn):
    id: str


class UserIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    right: Literal["sehen", "anlegen"] = "sehen"   # eigene Felder nur sehen oder auch neue anlegen


class User(BaseModel):
    id: str
    name: str
    right: Literal["sehen", "anlegen", "admin"]
