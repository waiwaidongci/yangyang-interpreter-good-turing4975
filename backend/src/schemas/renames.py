from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RenameInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    office: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    old_language: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    new_language: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    effective_week: int = Field(ge=1, le=52)

    @model_validator(mode="after")
    def corrected_name_differs(self):
        if self.old_language == self.new_language:
            raise ValueError("A correction must name a different spelling.")
        return self


class RenameItem(BaseModel):
    id: int
    ledger_seq: int
    office: str
    old_language: str
    new_language: str
    effective_week: int
    recorded_at: datetime


class SlipIssueInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    capacity: int = Field(ge=0, le=500)


class CloseSlipsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str = Field(min_length=8, max_length=600)


class SlipItem(BaseModel):
    id: int
    ledger_seq: int
    run_id: UUID
    office: str
    language: str
    original_language: str
    combination: str
    original_combination: str
    capacity: int
    position: int
    scores: dict
    status: str
    issued_at: datetime
    closed_at: datetime | None
    disposition: str | None
