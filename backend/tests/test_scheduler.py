"""核心排程引擎规则测试。

固定评估日 T = 2026-12-02，所有断言日期均可独立复算。
覆盖需求中的六个难点：种类日龄差异 / 连打针数与间隔上下限 /
母源抗体针次无效 / 漏打重启 / 狂犬年加强 / 转入记录不全保守排程。
"""

from datetime import date, timedelta

import pytest

from app.guidelines import PROTOCOLS
from app.scheduler import (
    ROLE_ADVISORY,
    ROLE_BOOSTER,
    ROLE_BOOSTER_RESTART,
    ROLE_PRIMARY,
    ST_OVERDUE,
    ST_OVERDUE_GRACE,
    ST_RESTART_MAKEUP,
    ST_DUE_TODAY,
    RecordInput,
    ScheduleRequest,
    build_schedule,
)

T = date(2026, 12, 2)


def make_req(species="dog", birth=date(2025, 1, 1), records=None,
             complete=True, as_of=T, horizon=730):
    return ScheduleRequest(
        species=species,
        birth_date=birth,
        records=records or [],
        records_complete=complete,
        as_of=as_of,
        horizon_days=horizon,
    )


def group_of(result, key):
    return next(g for g in result.groups if g.vaccine == key)


def core_doses(result):
    return group_of(result, "core").doses


def rabies_doses(result):
    return group_of(result, "rabies").doses


def counted_primary(doses):
    return [d for d in doses if d.role == ROLE_PRIMARY and d.counts]


# ---------------------------------------------------------------------------
# R1 + R2 + R3：种类首免日龄差异、3 针、间隔上下限、母源抗体对账
# ---------------------------------------------------------------------------

def test_dog_and_cat_have_different_first_age_and_fresh_schedule():
    birth = date(2026, 10, 20)  # 评估日当天 43 日龄

    dog = build_schedule(make_req("dog", birth=birth))
    cat = build_schedule(make_req("cat", birth=birth))
    dg = group_of(dog, "core")
    cg = group_of(cat, "core")

    dog_spec = PROTOCOLS["dog"]["core"]
    cat_spec = PROTOCOLS["cat"]["core"]
    assert dog_spec.start_age_days == 42
    assert cat_spec.start_age_days == 56
    assert dog_spec.maternal_block_end_days == 84
    assert cat_spec.maternal_block_end_days == 112

    # 犬首针可在评估日（已过 42 日龄门槛）；猫首针须等到出生+56 天 = 12-15
    assert dg.doses[0].dose_date == T
    assert cg.doses[0].dose_date == birth + timedelta(days=56) == date(2026, 12, 15)
    assert dg.doses[0].dose_date < cg.doses[0].dose_date

    # 两个物种都必须凑满 3 针“有效”首免
    dog_primary = counted_primary(dg.doses)
    cat_primary = counted_primary(cg.doses)
    assert [d.seq for d in dog_primary] == [1, 2, 3]
    assert [d.seq for d in cat_primary] == [1, 2, 3]

    # 所有计入的首免针日龄都跨过各自的母源抗体窗口
    for d in dog_primary:
        assert d.age_days >= dog_spec.maternal_block_end_days
    for d in cat_primary:
        assert d.age_days >= cat_spec.maternal_block_end_days

    # 母源期内排出的指南程序针被标记为不计效
    dog_advisory = [d for d in dg.doses if d.role == ROLE_ADVISORY]
    cat_advisory = [d for d in cg.doses if d.role == ROLE_ADVISORY]
    assert len(dog_advisory) == 2  # 43 日龄、64 日龄两针在 <84 窗口内
    assert len(cat_advisory) == 3  # 56/77/98 日龄三针在 <112 窗口内
    assert all(not d.counts for d in dog_advisory + cat_advisory)

    # 首免程序内相邻计划针间隔一律为推荐 21 天，且落在 [14,28] 上下限内
    # （年度加强针间隔 365 天，不在此约束内）
    for g, spec in ((dg, dog_spec), (cg, cat_spec)):
        course = [d for d in g.doses if d.role in (ROLE_PRIMARY, ROLE_ADVISORY)]
        dates = [d.dose_date for d in course]
        gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
        assert gaps
        assert all(gap == spec.interval_nominal_days for gap in gaps)
        assert all(spec.interval_min_days <= gap <= spec.interval_max_days for gap in gaps)


def test_dog_newborn_countable_series_lands_after_mda_window():
    # 出生即评估日的幼犬：常规针 42/63 日龄不计，有效针从 84 日龄后开始
    birth = T
    result = build_schedule(make_req("dog", birth=birth))
    primaries = counted_primary(core_doses(result))
    assert primaries[0].dose_date == birth + timedelta(days=84)  # 恰在窗口边界，规则为 < 才无效
    assert [d.dose_date for d in primaries] == [
        birth + timedelta(days=84),
        birth + timedelta(days=105),
        birth + timedelta(days=126),
    ]


# ---------------------------------------------------------------------------
# R3：历史记录中母源期/低日龄针次不算数，驱动续排
# ---------------------------------------------------------------------------

def test_maternal_and_too_early_records_are_invalid_and_continue_series():
    birth = date(2026, 6, 1)
    records = [
        RecordInput("core", date(2026, 7, 15)),   # 44 日龄：过 42 门槛但在母源期 -> 无效
        RecordInput("core", date(2026, 8, 20)),   # 80 日龄 <84 -> 母源无效
        RecordInput("core", date(2026, 11, 20)),  # 172 日龄 -> 有效第 1 针
    ]
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")

    assert [e.valid for e in g.evaluations] == [False, False, True]
    codes = [set(e.reason_codes) for e in g.evaluations]
    assert "maternal_antibody" in codes[0]
    assert "maternal_antibody" in codes[1]
    assert g.effective_done == 1
    assert g.state == "in_progress"

    primaries = counted_primary(g.doses)
    assert [d.seq for d in primaries] == [2, 3]
    assert [d.dose_date for d in primaries] == [date(2026, 12, 11), date(2027, 1, 1)]
    # 第一针窗口锚定最后一有效记录（11-20）：[+14, +28]
    assert primaries[0].earliest == date(2026, 12, 4)
    assert primaries[0].latest == date(2026, 12, 18)
    assert primaries[0].status == "scheduled"


def test_only_maternal_records_means_full_effective_course_from_today():
    birth = date(2026, 9, 1)  # T 时 92 日龄，已过犬母源窗口
    records = [RecordInput("core", date(2026, 10, 1))]  # 30 日龄，低于首免门槛+母源期
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")
    assert g.evaluations[0].valid is False
    assert {"below_start_age", "maternal_antibody"} <= set(g.evaluations[0].reason_codes)
    primaries = counted_primary(g.doses)
    assert [d.dose_date for d in primaries] == [T, T + timedelta(days=21), T + timedelta(days=42)]
    assert all(d.status in (ST_DUE_TODAY, "scheduled") for d in primaries)


# ---------------------------------------------------------------------------
# R4：漏打超过阈值 -> 重新开始（记录分段 + 评估日逾期两种触发）
# ---------------------------------------------------------------------------

def test_record_gap_beyond_restart_threshold_starts_new_course():
    birth = date(2025, 1, 1)
    records = [
        RecordInput("core", date(2026, 3, 1)),
        RecordInput("core", date(2026, 3, 22)),   # 与上针间隔 21 天，同课程
        RecordInput("core", date(2026, 11, 25)),  # 距上针 248 天 > 42 -> 新课第 1 针
    ]
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")
    assert g.restart_count == 1
    assert g.effective_done == 1  # 只认最新课程
    assert g.state == "in_progress"
    primaries = counted_primary(g.doses)
    assert [d.seq for d in primaries] == [2, 3]
    # 锚点 11-25 + 21 = 12-16（未来）
    assert primaries[0].dose_date == date(2026, 12, 16)
    assert any("超过漏打重启阈值" in n for n in g.notes)


def test_planning_time_lapse_triggers_full_restart_today():
    birth = date(2025, 1, 1)
    anchor = T - timedelta(days=60)  # 60 天前打了第 1 有效针
    records = [RecordInput("core", anchor)]
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")
    assert g.state == "restarted"
    assert g.restart_count >= 1
    assert any("重新开始" in n for n in g.notes)
    primaries = counted_primary(g.doses)
    assert [d.dose_date for d in primaries] == [T, T + timedelta(days=21), T + timedelta(days=42)]
    assert all(d.role == ROLE_PRIMARY for d in primaries)


def test_restart_boundary_exactly_42_days_continues_but_overdue():
    birth = date(2025, 1, 1)
    anchor = T - timedelta(days=42)  # 恰好阈值：规则为“超过”才重启
    result = build_schedule(make_req("dog", birth=birth,
                                     records=[RecordInput("core", anchor)]))
    g = group_of(result, "core")
    assert g.state == "in_progress"
    assert g.restart_count == 0
    first = counted_primary(g.doses)[0]
    assert first.dose_date == T
    assert first.status == ST_OVERDUE  # 已超间隔上限 28 天


def test_43_days_past_threshold_restarts():
    birth = date(2025, 1, 1)
    anchor = T - timedelta(days=43)
    result = build_schedule(make_req("cat", birth=birth,
                                     records=[RecordInput("core", anchor)]))
    g = group_of(result, "core")
    assert g.state == "restarted"
    assert counted_primary(g.doses)[0].dose_date == T


# ---------------------------------------------------------------------------
# R5：狂犬疫苗按年加强 + 逾期宽限
# ---------------------------------------------------------------------------

def test_rabies_annual_booster_upcoming():
    birth = date(2024, 1, 1)
    last = date(2025, 12, 15)  # +365 = 2026-12-15，晚于评估日 T=12-02 -> 未到期
    result = build_schedule(make_req("dog", birth=birth,
                                     records=[RecordInput("rabies", last)]))
    g = group_of(result, "rabies")
    assert g.state == "complete"
    boosters = [d for d in g.doses if d.role == ROLE_BOOSTER]
    assert boosters[0].dose_date == last + timedelta(days=365) == date(2026, 12, 15)
    assert boosters[0].status == "scheduled"
    # 后续年度链每 365 天
    assert (boosters[1].dose_date - boosters[0].dose_date).days == 365


def test_rabies_overdue_within_grace_makeup_today():
    birth = date(2024, 1, 1)
    last = date(2025, 11, 20)  # 应于 2026-11-20 加强，T 时逾期 12 天（<30 宽限）
    result = build_schedule(make_req("dog", birth=birth,
                                     records=[RecordInput("rabies", last)]))
    g = group_of(result, "rabies")
    first = g.doses[0]
    assert first.dose_date == T
    assert first.status == ST_OVERDUE_GRACE
    assert first.role == ROLE_BOOSTER
    assert any("宽限期" in n for n in g.notes)


def test_rabies_overdue_beyond_grace_restarts_cycle():
    birth = date(2024, 1, 1)
    last = date(2025, 9, 1)  # 应于 2026-09-01 加强，T 时逾期 92 天 > 30
    result = build_schedule(make_req("dog", birth=birth,
                                     records=[RecordInput("rabies", last)]))
    g = group_of(result, "rabies")
    assert g.restart_count == 1
    first = g.doses[0]
    assert first.dose_date == T
    assert first.status == ST_RESTART_MAKEUP
    assert first.role == ROLE_BOOSTER_RESTART
    assert any("重新接种" in n for n in g.notes)


def test_rabies_before_90_days_invalid_then_primary_at_90_days():
    birth = date(2026, 9, 1)  # T 时 92 日龄
    records = [RecordInput("rabies", date(2026, 10, 1))]  # 30 日龄接种狂犬，不合规
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "rabies")
    assert g.evaluations[0].valid is False
    assert "below_start_age" in g.evaluations[0].reason_codes
    primary = next(d for d in g.doses if d.role == ROLE_PRIMARY)
    assert primary.dose_date == T  # 已满 90 日龄
    assert primary.age_days >= 90


# ---------------------------------------------------------------------------
# R5b：核心首免完成后自动接年度加强
# ---------------------------------------------------------------------------

def test_completed_core_series_schedules_annual_booster():
    birth = date(2025, 1, 1)
    records = [
        RecordInput("core", date(2026, 3, 1)),
        RecordInput("core", date(2026, 3, 22)),
        RecordInput("core", date(2026, 4, 12)),
    ]
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")
    assert g.state == "complete"
    assert g.effective_done == 3
    assert all(d.role == ROLE_BOOSTER for d in g.doses)
    assert g.doses[0].dose_date == date(2027, 4, 12)  # 末针 +365


# ---------------------------------------------------------------------------
# R6：外地转入记录不全 -> 最保守重排
# ---------------------------------------------------------------------------

def test_incomplete_transfer_records_are_ignored_and_full_program_planned():
    birth = date(2026, 6, 1)  # T 时 184 日龄，全部年龄门槛已过
    records = [
        RecordInput("core", date(2026, 9, 1), note="外地免疫本，针次不清"),
        RecordInput("rabies", date(2026, 10, 1), note="有狂犬证但信息不全"),
    ]
    result = build_schedule(
        make_req("cat", birth=birth, records=records, complete=False)
    )
    assert result.warnings and "最保守" in result.warnings[0]
    for key in ("core", "rabies"):
        g = group_of(result, key)
        assert all(not e.valid for e in g.evaluations)
        assert all("transfer_incomplete" in e.reason_codes for e in g.evaluations)
        assert g.effective_done == 0
    core = group_of(result, "core")
    assert [d.dose_date for d in counted_primary(core.doses)] == [
        T, T + timedelta(days=21), T + timedelta(days=42)
    ]
    rab = group_of(result, "rabies")
    assert next(d for d in rab.doses if d.role == ROLE_PRIMARY).dose_date == T


def test_complete_local_records_are_trusted_even_with_irregular_dates():
    # 记录完整（本院录入）时，非母源期的真实针次照常采信；
    # 日期间隔不规整（13 天，略短于推荐）只影响后续排程锚点，不否定已打针次。
    birth = date(2024, 1, 1)
    records = [RecordInput("core", date(2026, 11, 15)), RecordInput("core", date(2026, 11, 28))]
    result = build_schedule(make_req("dog", birth=birth, records=records))
    g = group_of(result, "core")
    assert all(e.valid for e in g.evaluations)
    assert g.effective_done == 2
    assert g.state == "in_progress"
    # 续排最后一针锚定最近记录 11-28 + 21 = 12-19
    assert counted_primary(g.doses)[0].dose_date == date(2026, 12, 19)


# ---------------------------------------------------------------------------
# 输入校验与输出结构
# ---------------------------------------------------------------------------

def test_birth_after_as_of_raises():
    with pytest.raises(ValueError):
        build_schedule(make_req(birth=T + timedelta(days=1)))


def test_result_serializable_and_timeline_sorted():
    result = build_schedule(make_req(
        "cat", birth=date(2026, 10, 20),
        records=[RecordInput("rabies", date(2026, 11, 1))],
    ))
    data = result.to_dict()
    assert data["species_label"] == "猫"
    assert data["age_label"]
    dates = [d["date"] for d in data["timeline"]]
    assert dates == sorted(dates)
    # 所有日期可 JSON 序列化（isoformat 字符串）
    import json
    json.dumps(data, ensure_ascii=False)
