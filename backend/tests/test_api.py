"""FastAPI 接口与档案存储测试（使用临时数据文件，不污染默认 data/）。"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import main
from app.store import PetStore

T = date(2026, 12, 2)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", PetStore(tmp_path / "pets.json"))
    with TestClient(main.app) as c:
        yield c


def _schedule_payload(**over):
    payload = {
        "species": "dog",
        "birth_date": "2026-10-20",
        "as_of": T.isoformat(),
        "records": [],
        "records_complete": True,
    }
    payload.update(over)
    return payload


def test_health_and_protocols(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r = client.get("/api/protocols")
    assert r.status_code == 200
    data = r.json()
    assert data["species"]["dog"]["groups"]["core"]["start_age_days"] == 42
    assert data["species"]["cat"]["groups"]["core"]["start_age_days"] == 56
    assert data["species"]["dog"]["groups"]["rabies"]["booster_interval_days"] == 365
    assert data["species"]["cat"]["groups"]["core"]["references"]


def test_schedule_endpoint_happy_path(client):
    r = client.post("/api/schedule", json=_schedule_payload())
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["species"] == "dog"
    assert len(data["groups"]) == 2
    core = next(g for g in data["groups"] if g["vaccine"] == "core")
    assert len([d for d in core["doses"] if d["role"] == "primary" and d["counts"]]) == 3
    assert data["timeline"], "时间线不应为空"


def test_schedule_endpoint_maternal_scenario(client):
    payload = _schedule_payload(
        species="cat",
        birth_date="2026-06-01",
        records=[{"vaccine": "core", "date": "2026-09-01", "note": "早期接种"}],
    )
    r = client.post("/api/schedule", json=payload)
    assert r.status_code == 200, r.text
    core = next(g for g in r.json()["groups"] if g["vaccine"] == "core")
    ev = core["evaluations"][0]
    assert ev["valid"] is False
    assert "maternal_antibody" in ev["reason_codes"]


def test_schedule_validation_errors(client):
    # 非法种类
    r = client.post("/api/schedule", json=_schedule_payload(species="bird"))
    assert r.status_code == 422
    # 出生日期晚于评估日
    r = client.post("/api/schedule", json=_schedule_payload(birth_date="2027-01-01"))
    assert r.status_code == 422
    # 记录日期晚于评估日
    r = client.post(
        "/api/schedule",
        json=_schedule_payload(records=[{"vaccine": "core", "date": "2027-01-01"}]),
    )
    assert r.status_code == 422
    # 非法疫苗项目
    r = client.post(
        "/api/schedule",
        json=_schedule_payload(records=[{"vaccine": "flu", "date": "2026-11-01"}]),
    )
    assert r.status_code == 422


def test_pet_crud_and_record_append(client):
    # 建档（含一条漏打场景记录）
    payload = _schedule_payload(
        pet_name="豆豆",
        birth_date="2025-01-01",
        records=[{"vaccine": "core", "date": (T - timedelta(days=60)).isoformat()}],
    )
    r = client.post("/api/pets", json=payload)
    assert r.status_code == 200, r.text
    pet = r.json()
    pid = pet["id"]
    assert pet["pet_name"] == "豆豆"
    assert pet["schedule"]["groups"][0]["state"] == "restarted"

    # 列表
    r = client.get("/api/pets")
    assert r.status_code == 200
    listed = r.json()["pets"]
    assert len(listed) == 1
    assert listed[0]["next_dose"] is not None

    # 详情
    r = client.get(f"/api/pets/{pid}")
    assert r.status_code == 200
    assert r.json()["id"] == pid

    # 登记今天补种第一针 -> 以今天为评估日重算，课程变为进行中
    r = client.post(f"/api/pets/{pid}/records",
                     json={"vaccine": "core", "date": T.isoformat(), "note": "重启首免第1针"})
    assert r.status_code == 200, r.text
    updated = r.json()
    assert len(updated["records"]) == 2
    core = next(g for g in updated["schedule"]["groups"] if g["vaccine"] == "core")
    assert core["state"] == "in_progress"
    assert core["effective_done"] == 1

    # 404
    assert client.get("/api/pets/nope").status_code == 404
    assert client.post("/api/pets/nope/records",
                       json={"vaccine": "rabies", "date": T.isoformat()}).status_code == 404

    # 删除
    assert client.delete(f"/api/pets/{pid}").status_code == 200
    assert client.get(f"/api/pets/{pid}").status_code == 404
