"""Response schemas — field names match the frontend TS types EXACTLY
(camelCase where the TS uses it) so the UI needs no changes when USE_MOCK flips.

Sources:
  IllegalRiskRow -> frontend/src/data/illegal-stay.ts
  VisaListRow / VisaExpireRow -> frontend/src/data/visa.ts
  UploadHistory -> frontend/src/data/upload.ts
"""

from pydantic import BaseModel


class Pill(BaseModel):
    label: str
    tone: str  # PillTone: red | amber | orange | blue | green | ...


class IllegalRiskRow(BaseModel):
    id: str
    name: str
    nation: str
    visa: str
    expDate: str          # "YYYY.MM.DD"
    expDateDanger: bool
    status: Pill


class VisaListRow(BaseModel):
    id: str
    name: str
    nation: str
    visa: str
    expDate: str


class VisaExpireRow(BaseModel):
    id: str
    name: str
    visa: str
    expDate: str
    dday: int
    tone: str


class UploadHistory(BaseModel):
    datetime: str          # "YYYY.MM.DD HH:mm"
    type: str              # short Korean subject, e.g. "학생 기본정보"
    uploader: str
    total: str             # "312명"
    success: str           # "308명"
    error: str             # "4명"
    file: str = ""         # the uploaded file's name; "" for uploads from before it was kept
    status: str = ""       # 현재 적용 중 | 대체됨 | 취소됨 | 병합 반영 | 이전 방식 (병합) (WO-U4, U5)
    can_undo: bool = False  # the last upload of the year: "이 업로드 취소" (WO-U5)
