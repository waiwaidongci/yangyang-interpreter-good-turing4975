"""Late language renames and the contact slips they touch."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from src.cache import write_allowed
from src.enums import Role
from src.errors import Problem
from src.schemas.renames import CloseSlipsInput, RenameInput, RenameItem, SlipIssueInput, SlipItem
from src.security import current_user, require
from src.services import renames, slips


router = APIRouter(tags=["Renames and contact slips"])


@router.post("/language-renames", response_model=RenameItem, status_code=201)
def record(data: RenameInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"rename:{user['id']}", 12):
        raise Problem(429, "rename_limited", "Rename quota reached.")
    return renames.record(data, user["id"])


@router.get("/language-renames", response_model=list[RenameItem])
def history(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return renames.list_renames(limit, offset)


@router.post("/runs/{run_id}/release/interpreter-label-checks")
def issue(run_id: UUID, data: SlipIssueInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"slip:{user['id']}", 20):
        raise Problem(429, "slip_limited", "Contact-slip quota reached.")
    return slips.issue(run_id, data.capacity, user["id"])


@router.get("/handoff-slips/{slip_id}", response_model=SlipItem)
def read(slip_id: Annotated[int, Path(ge=1)], _user=Depends(current_user)):
    return slips.read(slip_id)


@router.post("/handoff-slips/{office}/{language}/close")
def close(
    office: Annotated[str, Path(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")],
    language: Annotated[str, Path(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")],
    data: CloseSlipsInput,
    user=Depends(require(Role.REVIEWER)),
):
    return slips.close(office, language, user["id"], data.note)
