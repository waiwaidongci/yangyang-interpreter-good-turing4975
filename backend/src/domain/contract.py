"""Input contract for 法律援助生僻语种备班."""
from pydantic import BaseModel, ConfigDict, Field


SLUG = 'yangyang-interpreter-good-turing'
TITLE = '法律援助生僻语种备班'
METHOD = 'Good–Turing 平滑频数编码'
TEAM = '柳津公共法律援助中心的两个接待站和三人口译协调组'
WORKFLOW = '调度员按语种和站点统计实际口译请求。按历史原始计数排班时，刚出现的组合被写成零需求，只有一笔的组合容易被忽略，同一语种在两个站的现场支持也不能相互代替。'
DOWNSTREAM = '发布按语种和站点的平滑频数编码、未见组合的总概率质量及带容量限制的临时候补队列。'
RESOURCE = 'interpreter-dispatch-cases'
SAMPLE_FILE = 'interpreter-roster-w18.json'
RENAME_RESOURCE = 'language-renames'
SLIP_RESOURCE = 'handoff-slips'
MIN_ROWS = 35


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True)
    id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    language: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    office: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    work_week: int = Field(ge=1, le=52)
    notice_hours: float = Field(ge=0, le=240)


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)
    holdout_weeks: int = Field(3, ge=1, le=5)


def normalize(rows):
    identifiers = {row["id"] for row in rows}
    if len(identifiers) != len(rows):
        raise ValueError("Observation IDs must be unique within a batch.")
    return rows
