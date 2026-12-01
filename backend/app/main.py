"""FastAPI 入口：疫苗日程 API + （可选）托管 Vue 构建产物。

启动（开发）：
    cd backend
    ../.venv/bin/uvicorn app.main:app --reload --port 8000

前端开发：
    cd frontend && npm run dev   # 5173 端口，/api 代理到 8000

生产单进程：
    cd frontend && npm run build
    cd backend && ../.venv/bin/uvicorn app.main:app --port 8000
    # 浏览器打开 http://127.0.0.1:8000 即同时得到 API 与前端页面
"""

from __future__ import annotations

from datetime import date as date_cls
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from .guidelines import protocol_public_dict
from .scheduler import RecordInput, ScheduleRequest, build_schedule
from .store import PetStore

BASE_DIR = Path(__file__).resolve().parents[1]
DIST_DIR = BASE_DIR.parent / "frontend" / "dist"

app = FastAPI(
    title="连锁宠物医院 · 疫苗接种日程 API",
    description="犬猫核心联苗与狂犬疫苗接种日程引擎：日龄门槛、间隔上下限、"
    "母源抗体判定、漏打重启、年度加强、转入记录保守排程。",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = PetStore()


# ---------------------------------------------------------------------------
# 请求模型
# ---------------------------------------------------------------------------

class RecordIn(BaseModel):
    vaccine: Literal["core", "rabies"] = Field(
        description="core=犬核心联苗/猫三联；rabies=狂犬病疫苗"
    )
    date: date_cls = Field(description="接种日期 YYYY-MM-DD")
    note: str = Field(default="", max_length=200)


class ScheduleIn(BaseModel):
    species: Literal["dog", "cat"]
    birth_date: date_cls
    pet_name: str | None = Field(default=None, max_length=50)
    records: list[RecordIn] = Field(default_factory=list)
    records_complete: bool = Field(
        default=True,
        description="免疫记录是否完整可信；外地转入记录不全时传 false，按最保守策略重排",
    )
    as_of: date_cls | None = Field(default=None, description="排程评估日，默认服务器当天")
    horizon_days: int = Field(default=730, ge=30, le=3650, description="年度加强展开视野（天）")

    @model_validator(mode="after")
    def _check_dates(self) -> "ScheduleIn":
        as_of = self.as_of or date_cls.today()
        if self.birth_date > as_of:
            raise ValueError("出生日期不能晚于评估日期")
        for r in self.records:
            if r.date > as_of:
                raise ValueError(f"接种记录日期 {r.date} 晚于评估日期 {as_of}")
        return self

    def to_request(self) -> ScheduleRequest:
        return ScheduleRequest(
            species=self.species,
            birth_date=self.birth_date,
            records=[RecordInput(vaccine=r.vaccine, date=r.date, note=r.note) for r in self.records],
            records_complete=self.records_complete,
            as_of=self.as_of,
            horizon_days=self.horizon_days,
            pet_name=self.pet_name,
        )


class PetCreateIn(ScheduleIn):
    """建档请求与排程请求同构（pet_name 建议填写）。"""


class RecordAppendIn(RecordIn):
    pass


# ---------------------------------------------------------------------------
# API 路由
# ---------------------------------------------------------------------------

@app.get("/api/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "service": "vet-vaccine-scheduler", "version": app.version}


@app.get("/api/protocols", tags=["meta"])
def get_protocols() -> dict:
    """返回全部免疫程序参数与指南依据，供前端展示与院方核对。"""
    return protocol_public_dict()


@app.post("/api/schedule", tags=["schedule"])
def create_schedule(payload: ScheduleIn) -> dict:
    """无状态排程：录入宠物信息与已打针记录，返回后续每一针的日期与判定。"""
    try:
        result = build_schedule(payload.to_request())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.post("/api/pets", tags=["pets"])
def create_pet(payload: PetCreateIn) -> dict:
    """建立宠物档案并保存首次日程。"""
    try:
        pet = store.create(payload.model_dump(mode="json"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return pet


@app.get("/api/pets", tags=["pets"])
def list_pets() -> dict:
    return {"pets": store.list_pets()}


@app.get("/api/pets/{pet_id}", tags=["pets"])
def get_pet(pet_id: str) -> dict:
    pet = store.get(pet_id)
    if pet is None:
        raise HTTPException(status_code=404, detail="宠物档案不存在")
    return pet


@app.post("/api/pets/{pet_id}/records", tags=["pets"])
def append_record(pet_id: str, record: RecordAppendIn) -> dict:
    """登记一次实际接种（如今天打了某针），追加记录并以接种日为评估日重算日程。"""
    try:
        pet = store.add_record(pet_id, record.model_dump(mode="json"))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="宠物档案不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return pet


@app.delete("/api/pets/{pet_id}", tags=["pets"])
def delete_pet(pet_id: str) -> dict:
    if not store.delete(pet_id):
        raise HTTPException(status_code=404, detail="宠物档案不存在")
    return {"deleted": pet_id}


# ---------------------------------------------------------------------------
# 前端静态产物（存在时单进程托管；必须放在所有 /api 路由之后挂载）
# ---------------------------------------------------------------------------

if DIST_DIR.exists():
    app.mount("/", StaticFiles(directory=str(DIST_DIR), html=True), name="frontend")
