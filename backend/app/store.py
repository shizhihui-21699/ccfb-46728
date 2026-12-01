"""宠物档案的极简 JSON 文件存储（连锁门店演示/小规模可用）。

生产环境可替换为 PostgreSQL + SQLAlchemy；引擎本身与存储无关。
每个档案保存录入信息与最近一次计算出的日程快照。
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .scheduler import (
    RecordInput,
    ScheduleRequest,
    ScheduleResult,
    build_schedule,
)

DEFAULT_DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "pets.json"


class PetStore:
    def __init__(self, path: Path | str = DEFAULT_DATA_FILE) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._items = {p["id"]: p for p in data.get("pets", [])}
            except (json.JSONDecodeError, KeyError):
                # 数据文件损坏不应阻止服务启动；备份后空库启动
                backup = self.path.with_suffix(".json.bak")
                self.path.rename(backup)
                self._items = {}

    def _save_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"pets": list(self._items.values())}
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @staticmethod
    def _request_from_payload(payload: dict[str, Any], as_of: str | None = None) -> ScheduleRequest:
        return ScheduleRequest(
            species=payload["species"],
            birth_date=_parse_date(payload["birth_date"]),
            records=[
                RecordInput(
                    vaccine=r["vaccine"],
                    date=_parse_date(r["date"]),
                    note=r.get("note", ""),
                )
                for r in payload.get("records", [])
            ],
            records_complete=payload.get("records_complete", True),
            as_of=_parse_date(as_of) if as_of else None,
            horizon_days=payload.get("horizon_days", 730),
            pet_name=payload.get("pet_name"),
        )

    def compute(self, payload: dict[str, Any], as_of: str | None = None) -> ScheduleResult:
        return build_schedule(self._request_from_payload(payload, as_of))

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            pid = uuid.uuid4().hex[:12]
            now = datetime.now().isoformat(timespec="seconds")
            result = self.compute(payload)
            pet = {
                "id": pid,
                "pet_name": payload.get("pet_name") or "未命名宠物",
                "species": payload["species"],
                "birth_date": payload["birth_date"],
                "records_complete": payload.get("records_complete", True),
                "horizon_days": payload.get("horizon_days", 730),
                "records": payload.get("records", []),
                "created_at": now,
                "updated_at": now,
                "schedule": result.to_dict(),
            }
            self._items[pid] = pet
            self._save_locked()
            return pet

    def list_pets(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {
                    "id": p["id"],
                    "pet_name": p["pet_name"],
                    "species": p["species"],
                    "birth_date": p["birth_date"],
                    "records_complete": p["records_complete"],
                    "record_count": len(p.get("records", [])),
                    "created_at": p["created_at"],
                    "updated_at": p["updated_at"],
                    "next_dose": _next_dose_summary(p),
                }
                for p in sorted(self._items.values(), key=lambda x: x["updated_at"], reverse=True)
            ]

    def get(self, pid: str) -> dict[str, Any] | None:
        with self._lock:
            return self._items.get(pid)

    def add_record(self, pid: str, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            pet = self._items.get(pid)
            if pet is None:
                raise KeyError(pid)
            pet["records"].append(record)
            pet["updated_at"] = datetime.now().isoformat(timespec="seconds")
            # 以记录登记日（通常是今天）作为评估日重算
            as_of = record.get("date")
            pet["schedule"] = self.compute(pet, as_of=as_of).to_dict()
            self._save_locked()
            return pet

    def delete(self, pid: str) -> bool:
        with self._lock:
            if pid not in self._items:
                return False
            del self._items[pid]
            self._save_locked()
            return True


def _parse_date(value: str):
    from datetime import date

    return date.fromisoformat(value)


def _next_dose_summary(pet: dict[str, Any]) -> dict[str, str] | None:
    schedule = pet.get("schedule") or {}
    timeline = schedule.get("timeline") or []
    future = [d for d in timeline if d.get("date", "") >= schedule.get("as_of", "")]
    if not future:
        return None
    nxt = sorted(future, key=lambda d: d["date"])[0]
    return {"date": nxt["date"], "title": nxt["title"], "vaccine": nxt["vaccine"]}
