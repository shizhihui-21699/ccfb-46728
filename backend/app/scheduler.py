"""疫苗接种日程核心引擎（纯 Python 标准库，无 Web 依赖，可独立测试）。

业务规则（与需求逐条对应）：

R1 种类差异：犬核心联苗 42 日龄起首免，猫三联 56 日龄起；狂犬均 90 日龄起。
   常量见 :mod:`app.guidelines`。
R2 首免连打 ``primary_doses`` 针，相邻针次间隔必须落在
   ``[interval_min_days, interval_max_days]``（推荐 nominal）内。
R3 母源抗体期内（犬 <84 日龄、猫 <112 日龄）接种的核心针**不计入有效针数**；
   低于首免最低日龄的针同样不计。引擎对历史记录与未来计划使用同一套判定。
R4 漏打：有效针之间（或距上一有效针到评估日）间隔超过 ``restart_gap_days``
   （42 天 = 间隔上限 28 + 宽限 14）→ 首免程序推倒重新开始。
R5 狂犬疫苗按 365 天年加强；逾期 30 天宽限内补打接续周期，超过宽限按重新接种。
R6 外地转入且记录不全（``records_complete=False``）：既往记录一律不采信，
   按最保守策略重排完整程序。

计划生成策略（MDA 对账）：
  对无有效首免记录的宠物，引擎先按指南时序排出常规程序针（首针 =
  max(评估日, 出生+首免日龄)，之后按推荐间隔递进，间隔始终满足上下限），
  再用 R3 的同一判定逐针标注 ``counts``；落在母源抗体期内的计划针标记为
  ``primary_advisory``（指南程序针，不计有效针数），并继续向后排针，
  直到凑满 ``primary_doses`` 针**有效**首免针。这样页面上既能看到按兽医
  指南的早期程序，也能看到按本院"母源期针次不算数"规则真正完成免疫
  所需的全部日期。已有有效记录的续排则从最后一有效针锚定，后续针次
  全部在母源期之后，逐针计入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from .guidelines import (
    DEFAULT_HORIZON_DAYS,
    PROTOCOLS,
    SPECIES_LABELS,
    ProgramSpec,
)

VaccineKey = Literal["core", "rabies"]

# 计划针角色
ROLE_PRIMARY = "primary"  # 计入有效针数的首免针
ROLE_ADVISORY = "primary_advisory"  # 母源期/低日龄的指南程序针，不计效
ROLE_BOOSTER = "booster"  # 年度加强
ROLE_BOOSTER_RESTART = "booster_restart"  # 年度针逾期超宽限，按重新接种

# 计划针状态
ST_SCHEDULED = "scheduled"  # 未来按推荐日期
ST_DUE_TODAY = "due_today"  # 评估日当天即可接种
ST_OVERDUE = "overdue"  # 已超间隔上限但仍在重启阈值内，尽快补
ST_OVERDUE_GRACE = "overdue_grace"  # 年度加强逾期但在宽限期内
ST_RESTART_MAKEUP = "restart_makeup"  # 超重启/宽限，今日按新程序补种
ST_ADVISORY = "advisory"  # 母源期参考针


@dataclass
class RecordInput:
    vaccine: str
    date: date
    note: str = ""


@dataclass
class ScheduleRequest:
    species: str
    birth_date: date
    records: list[RecordInput] = field(default_factory=list)
    records_complete: bool = True
    as_of: date | None = None
    horizon_days: int = DEFAULT_HORIZON_DAYS
    pet_name: str | None = None


@dataclass
class PlannedDose:
    vaccine: str
    vaccine_name: str
    role: str
    title: str
    dose_date: date
    age_days: int
    counts: bool
    status: str
    earliest: date | None = None
    latest: date | None = None
    seq: int | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "vaccine": self.vaccine,
            "vaccine_name": self.vaccine_name,
            "role": self.role,
            "title": self.title,
            "date": self.dose_date.isoformat(),
            "age_days": self.age_days,
            "counts": self.counts,
            "status": self.status,
            "earliest": self.earliest.isoformat() if self.earliest else None,
            "latest": self.latest.isoformat() if self.latest else None,
            "seq": self.seq,
            "warnings": self.warnings,
        }


@dataclass
class RecordEvaluation:
    vaccine: str
    date: date
    age_days: int
    valid: bool
    reason_codes: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "vaccine": self.vaccine,
            "date": self.date.isoformat(),
            "age_days": self.age_days,
            "valid": self.valid,
            "reason_codes": self.reason_codes,
            "reasons": self.reasons,
            "note": self.note,
        }


@dataclass
class GroupSchedule:
    vaccine: str
    name: str
    short_name: str
    kind: str
    state: str  # not_started | in_progress | complete | restarted
    required_primary: int
    effective_done: int
    total_records: int
    restart_count: int
    doses: list[PlannedDose]
    evaluations: list[RecordEvaluation]
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "vaccine": self.vaccine,
            "name": self.name,
            "short_name": self.short_name,
            "kind": self.kind,
            "state": self.state,
            "required_primary": self.required_primary,
            "effective_done": self.effective_done,
            "total_records": self.total_records,
            "restart_count": self.restart_count,
            "doses": [d.to_dict() for d in self.doses],
            "evaluations": [e.to_dict() for e in self.evaluations],
            "notes": self.notes,
        }


@dataclass
class ScheduleResult:
    species: str
    species_label: str
    pet_name: str | None
    birth_date: date
    as_of: date
    age_days_today: int
    records_complete: bool
    horizon_days: int
    groups: list[GroupSchedule]
    warnings: list[str]
    policy: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        timeline = sorted(
            (d for g in self.groups for d in g.doses),
            key=lambda d: (d.dose_date, 0 if d.vaccine == "core" else 1, d.seq or 0),
        )
        return {
            "species": self.species,
            "species_label": self.species_label,
            "pet_name": self.pet_name,
            "birth_date": self.birth_date.isoformat(),
            "as_of": self.as_of.isoformat(),
            "age_days_today": self.age_days_today,
            "age_label": age_label(self.age_days_today),
            "records_complete": self.records_complete,
            "horizon_days": self.horizon_days,
            "warnings": self.warnings,
            "policy": self.policy,
            "groups": [g.to_dict() for g in self.groups],
            "timeline": [d.to_dict() for d in timeline],
        }


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------

def age_label(days: int) -> str:
    """把日龄翻译成中文月龄/岁龄标签。"""
    if days < 0:
        return "未出生"
    if days < 30:
        return f"{days} 日龄"
    months = days // 30
    rem = days % 30
    if months < 12:
        return f"{months} 个月" + (f"零{rem}天" if rem else "")
    years = months // 12
    months_left = months % 12
    return f"{years} 岁" + (f"{months_left} 个月" if months_left else "")


def _is_countable(spec: ProgramSpec, age_days: int) -> tuple[bool, list[str], list[str]]:
    """同一套有效性判定，同时用于历史记录与未来计划针。

    返回 (是否有效, 原因码, 中文原因)。
    """
    codes: list[str] = []
    msgs: list[str] = []
    if age_days < spec.start_age_days:
        codes.append("below_start_age")
        msgs.append(
            f"日龄 {age_days} 天低于{spec.short_name}首免最低日龄 "
            f"{spec.start_age_days} 天"
        )
    if spec.maternal_block_end_days is not None and age_days < spec.maternal_block_end_days:
        codes.append("maternal_antibody")
        msgs.append(
            f"日龄 {age_days} 天处于母源抗体干扰期（<{spec.maternal_block_end_days} 天），"
            "该针不计入有效针数"
        )
    return (not codes), codes, msgs


# ---------------------------------------------------------------------------
# 记录评估
# ---------------------------------------------------------------------------

def evaluate_records(
    spec: ProgramSpec,
    records: list[RecordInput],
    birth: date,
    trust_records: bool,
) -> list[RecordEvaluation]:
    evals: list[RecordEvaluation] = []
    for rec in sorted(records, key=lambda r: r.date):
        age = (rec.date - birth).days
        valid, codes, msgs = _is_countable(spec, age)
        if not trust_records:
            codes.append("transfer_incomplete")
            msgs.append("外地转入记录不全，按最保守策略不予采信")
            valid = False
        evals.append(
            RecordEvaluation(
                vaccine=spec.key,
                date=rec.date,
                age_days=age,
                valid=valid,
                reason_codes=codes,
                reasons=msgs,
                note=rec.note,
            )
        )
    return evals


# ---------------------------------------------------------------------------
# 年度加强链（狂犬 / 核心完成后的年加强）
# ---------------------------------------------------------------------------

def _plan_annual_chain(
    spec: ProgramSpec,
    anchor: date,
    as_of: date,
    horizon_days: int,
    birth: date,
    doses: list[PlannedDose],
    notes: list[str],
    restart_count: int,
    *,
    title_prefix: str | None = None,
) -> int:
    """从 ``anchor``（最后一有效针日期）排年度加强针到视野终点。

    返回可能新增的重启次数（逾期超宽限计一次重启）。
    """
    interval = spec.booster_interval_days
    grace = spec.booster_overdue_grace_days
    early = spec.annual_early_tolerance_days
    horizon_end = as_of + timedelta(days=horizon_days)

    due = anchor + timedelta(days=interval)
    if as_of <= due:
        first_date = due
        first_status = ST_SCHEDULED
        first_role = ROLE_BOOSTER
    elif as_of <= due + timedelta(days=grace):
        first_date = as_of
        first_status = ST_OVERDUE_GRACE
        first_role = ROLE_BOOSTER
        notes.append(
            f"{spec.short_name}年度加强应于 {due.isoformat()} 接种，已逾期但在 "
            f"{grace} 天宽限期内，建议今日尽快补打，周期自补打日重新计算。"
        )
    else:
        first_date = as_of
        first_status = ST_RESTART_MAKEUP
        first_role = ROLE_BOOSTER_RESTART
        restart_count += 1
        notes.append(
            f"{spec.short_name}年度加强应于 {due.isoformat()} 接种，逾期超过 "
            f"{grace} 天宽限期，按补种规则视为重新接种，建议今日接种并自今日起"
            f"重新计算 {interval} 天年度周期。"
        )

    prefix = title_prefix or spec.short_name
    # 生成链：第一针按逾期调整后的日期，之后每 365 天递进
    for j in range(0, 20):
        dose_date = first_date + timedelta(days=interval * j)
        if dose_date > horizon_end and j > 0:
            break
        if j == 0:
            status, role = first_status, first_role
            warnings: list[str] = []
            if status in (ST_OVERDUE_GRACE, ST_RESTART_MAKEUP):
                warnings.append(
                    "已逾期，请尽快安排接种"
                    if status == ST_OVERDUE_GRACE
                    else "逾期超宽限，按重新接种处理"
                )
        else:
            status, role = ST_SCHEDULED, ROLE_BOOSTER
            warnings = []
        window_center = dose_date if j > 0 else due
        doses.append(
            PlannedDose(
                vaccine=spec.key,
                vaccine_name=spec.name,
                role=role,
                title=f"{prefix}年度加强（计划第 {j + 1} 次）",
                dose_date=dose_date,
                age_days=(dose_date - birth).days,
                counts=True,
                status=status,
                earliest=window_center - timedelta(days=early),
                latest=window_center + timedelta(days=grace),
                seq=j + 1,
                warnings=warnings,
            )
        )
    return restart_count


# ---------------------------------------------------------------------------
# 单项目排程
# ---------------------------------------------------------------------------

def plan_group(
    spec: ProgramSpec,
    req: ScheduleRequest,
    records: list[RecordInput],
    as_of: date,
) -> GroupSchedule:
    birth = req.birth_date
    trust = req.records_complete
    notes: list[str] = []
    warnings: list[str] = []
    restart_count = 0

    evaluations = evaluate_records(spec, records, birth, trust)
    effective_dates = [e.date for e in evaluations if e.valid]

    doses: list[PlannedDose] = []

    # ---- 课程分段：有效针之间超过重启阈值 -> 旧课程作废，新课从该针开始 ----
    courses: list[list[date]] = []
    if spec.kind == "series":
        for ed in effective_dates:
            if not courses:
                courses.append([ed])
                continue
            prev = courses[-1][-1]
            gap = (ed - prev).days
            if spec.restart_gap_days is not None and gap > spec.restart_gap_days:
                restart_count += 1
                notes.append(
                    f"{spec.short_name}有效针 {prev.isoformat()} 与 {ed.isoformat()} "
                    f"相隔 {gap} 天，超过漏打重启阈值 {spec.restart_gap_days} 天，"
                    "此前首免课程作废，该针起按新程序计算。"
                )
                courses.append([ed])
            else:
                courses[-1].append(ed)
        active = courses[-1] if courses else []
    else:
        # 狂犬为年度项目：最新有效针即周期锚点
        active = effective_dates[-1:] if effective_dates else []

    # 保守模式：不采信任何记录，清空有效课程
    if not trust:
        active = []
        notes.append(
            f"外地转入且{spec.short_name}免疫记录不全，既往针次不予采信，"
            "按最保守情况重新编排完整程序。"
        )

    k = len(active)
    state = "not_started"
    n_required = spec.primary_doses
    nominal = spec.interval_nominal_days or 21
    dmin = spec.interval_min_days or nominal
    dmax = spec.interval_max_days or nominal

    # ---- 评估日仍未补下一有效针且距锚点超阈值 -> 计划时判定漏打重启 ----
    # 仅适用于尚未完成的首免课程；已完成（k>=N）的课程进入年度加强节奏，
    # 逾期由年度链的宽限/重新接种逻辑处理。
    if spec.kind == "series" and 0 < k < n_required and spec.restart_gap_days is not None:
        anchor = active[-1]
        gap_now = (as_of - anchor).days
        if gap_now > spec.restart_gap_days:
            restart_count += 1
            state = "restarted"
            notes.append(
                f"距上一有效{spec.short_name}针（{anchor.isoformat()}）已 {gap_now} 天，"
                f"超过漏打重启阈值 {spec.restart_gap_days} 天，首免程序重新开始。"
            )
            active = []
            k = 0


    completion_anchor: date | None = None  # 首免完成锚点（用于年加强）

    if spec.kind == "annual" and spec.key == "rabies":
        # 狂犬疫苗：有有效记录 -> 年度链；无记录 -> 先排首免（满 90 日龄）再排年加强
        if k == 0:
            first_date = max(as_of, birth + timedelta(days=spec.start_age_days))
            age = (first_date - birth).days
            status = ST_DUE_TODAY if first_date == as_of else ST_SCHEDULED
            doses.append(
                PlannedDose(
                    vaccine=spec.key,
                    vaccine_name=spec.name,
                    role=ROLE_PRIMARY,
                    title="狂犬病疫苗首免",
                    dose_date=first_date,
                    age_days=age,
                    counts=True,
                    status=status,
                    earliest=birth + timedelta(days=spec.start_age_days),
                    latest=None,
                    seq=1,
                    warnings=[] if status == ST_SCHEDULED else ["已满 3 月龄，今日即可接种"],
                )
            )
            state = "in_progress"
            completion_anchor = first_date
        else:
            state = "complete"
            completion_anchor = active[-1]
            notes.append(f"已有有效狂犬疫苗记录（最近 {active[-1].isoformat()}），按年度周期排加强。")
        restart_count = _plan_annual_chain(
            spec, completion_anchor, as_of, req.horizon_days, birth, doses, notes, restart_count
        )

    else:
        # ---- 核心联苗（series）----
        if k >= n_required:
            state = "complete"
            completion_anchor = active[-1]
            notes.append(
                f"已有 {k} 针有效{spec.short_name}首免记录（要求 {n_required} 针），"
                "首免完成，转入每 365 天年度加强。"
            )
            restart_count = _plan_annual_chain(
                spec, completion_anchor, as_of, req.horizon_days, birth, doses, notes, restart_count
            )
        else:
            need = n_required - k
            if k > 0:
                state = "in_progress"
                anchor = active[-1]
                first_nominal = anchor + timedelta(days=nominal)
                if as_of <= first_nominal:
                    first_date = first_nominal
                    first_status = ST_SCHEDULED
                    first_warnings: list[str] = []
                else:
                    first_date = as_of
                    if as_of > anchor + timedelta(days=dmax):
                        first_status = ST_OVERDUE
                        first_warnings = [
                            f"距上一针已超过推荐间隔上限 {dmax} 天，建议尽快接种；"
                            f"若距上针超过 {spec.restart_gap_days} 天将需重新开始"
                        ]
                    else:
                        first_status = ST_DUE_TODAY
                        first_warnings = ["已到推荐接种窗口，今日即可接种"]
                prev = anchor
                for i in range(need):
                    if i == 0:
                        dose_date = first_date
                        status = first_status
                        warns = list(first_warnings)
                    else:
                        dose_date = prev + timedelta(days=nominal)
                        status = ST_SCHEDULED
                        warns = []
                    doses.append(
                        PlannedDose(
                            vaccine=spec.key,
                            vaccine_name=spec.name,
                            role=ROLE_PRIMARY,
                            title=f"{spec.short_name}首免第 {k + i + 1} 针",
                            dose_date=dose_date,
                            age_days=(dose_date - birth).days,
                            counts=True,
                            status=status,
                            earliest=prev + timedelta(days=dmin),
                            latest=prev + timedelta(days=dmax),
                            seq=k + i + 1,
                            warnings=warns,
                        )
                    )
                    prev = dose_date
                completion_anchor = prev  # 最后一针（计划）日期
                notes.append(
                    f"已有 {k} 针有效首免，续排 {need} 针；相邻间隔按推荐 {nominal} 天"
                    f"（允许 {dmin}–{dmax} 天）。"
                )
            else:
                # 无有效首免课程：按指南时序向前生成，MDA 判定逐针对账，凑满 need 针有效
                state = "restarted" if state == "restarted" else "not_started"
                cursor = max(as_of, birth + timedelta(days=spec.start_age_days))
                prev_admin: date | None = None
                counted = 0
                advisory_count = 0
                guard = 0
                while counted < need and guard < 30:
                    guard += 1
                    age = (cursor - birth).days
                    countable, codes, msgs = _is_countable(spec, age)
                    if prev_admin is None:
                        earliest = birth + timedelta(days=spec.start_age_days)
                        latest = None
                    else:
                        earliest = prev_admin + timedelta(days=dmin)
                        latest = prev_admin + timedelta(days=dmax)
                    if countable:
                        counted += 1
                        status = ST_DUE_TODAY if cursor == as_of else ST_SCHEDULED
                        doses.append(
                            PlannedDose(
                                vaccine=spec.key,
                                vaccine_name=spec.name,
                                role=ROLE_PRIMARY,
                                title=f"{spec.short_name}首免第 {counted} 针（有效）",
                                dose_date=cursor,
                                age_days=age,
                                counts=True,
                                status=status,
                                earliest=earliest,
                                latest=latest,
                                seq=counted,
                                warnings=[] if status == ST_SCHEDULED else ["今日即可接种"],
                            )
                        )
                        completion_anchor = cursor
                    else:
                        advisory_count += 1
                        doses.append(
                            PlannedDose(
                                vaccine=spec.key,
                                vaccine_name=spec.name,
                                role=ROLE_ADVISORY,
                                title=f"{spec.short_name}指南程序针（不计有效针数）",
                                dose_date=cursor,
                                age_days=age,
                                counts=False,
                                status=ST_ADVISORY,
                                earliest=earliest,
                                latest=latest,
                                seq=None,
                                warnings=msgs,
                            )
                        )
                    prev_admin = cursor
                    cursor = cursor + timedelta(days=nominal)
                if state == "restarted":
                    notes.append("漏打超期重启后的完整首免程序如下，首针建议今日接种。")
                elif advisory_count > 0:
                    notes.append(
                        f"按{SPECIES_LABELS[req.species]}的免疫程序自 {spec.start_age_days} 日龄起"
                        f"排针，每针间隔 {nominal} 天（{dmin}–{dmax} 天）；其中 "
                        f"{advisory_count} 针落在母源抗体期（<{spec.maternal_block_end_days} 日龄）"
                        "按规则不计有效针数，已继续向后补足 3 针有效首免。"
                    )
                else:
                    notes.append(
                        f"无有效{spec.short_name}首免记录，自评估日起排 {n_required} 针有效首免，"
                        f"每针间隔推荐 {nominal} 天（允许 {dmin}–{dmax} 天），首针今日即可接种。"
                    )
            # 首免（含计划中的有效末针）完成后接年度加强
            assert completion_anchor is not None
            restart_count = _plan_annual_chain(
                spec, completion_anchor, as_of, req.horizon_days, birth, doses, notes, restart_count
            )

    # 排序：按日期；同日核心在前
    doses.sort(key=lambda d: (d.dose_date, 0 if d.vaccine == "core" else 1, d.seq or 0))

    if any(e.reason_codes for e in evaluations):
        invalid_n = sum(1 for e in evaluations if not e.valid)
        if invalid_n:
            notes.append(f"历史记录中有 {invalid_n} 针未通过有效性判定，已在记录明细中标注原因。")

    return GroupSchedule(
        vaccine=spec.key,
        name=spec.name,
        short_name=spec.short_name,
        kind=spec.kind,
        state=state,
        required_primary=n_required if spec.kind == "series" else 1,
        effective_done=min(k, n_required) if spec.kind == "series" else (1 if k else 0),
        total_records=len(records),
        restart_count=restart_count,
        doses=doses,
        evaluations=evaluations,
        notes=notes,
    )


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

POLICY_DESCRIPTION = {
    "rules": [
        "R1 种类首免日龄：犬核心联苗 42 日龄、猫三联 56 日龄；狂犬 90 日龄。",
        "R2 首免连打 3 针，间隔 14–28 天，推荐 21 天。",
        "R3 母源抗体期内（犬<84 日龄、猫<112 日龄）的针次不计入有效针数，引擎自动补足。",
        "R4 距上一有效针超过 42 天（间隔上限 28+宽限 14）按漏打重启，重排完整首免。",
        "R5 狂犬及完成后的核心苗每 365 天加强；逾期 30 天宽限内补打接续，超期按重新接种。",
        "R6 外地转入记录不全时不采信既往记录，按最保守策略重排全套程序。",
    ],
    "date_convention": "所有日期为公历日期；间隔按自然日计算；评估日默认服务器当天，可由请求覆盖。",
}


def build_schedule(req: ScheduleRequest) -> ScheduleResult:
    as_of = req.as_of or date.today()
    if req.birth_date > as_of:
        raise ValueError("出生日期晚于评估日期，请检查录入")
    if req.horizon_days < 30 or req.horizon_days > 3650:
        raise ValueError("horizon_days 需在 30–3650 之间")

    top_warnings: list[str] = []
    if not req.records_complete:
        top_warnings.append(
            "⚠ 外地转入 / 免疫记录不全：已按最保守策略处理——既往针次全部不采信，"
            "为该宠物重新编排完整的核心首免与狂犬程序。"
        )

    groups = [
        plan_group(PROTOCOLS[req.species]["core"], req,
                   [r for r in req.records if r.vaccine == "core"], as_of),
        plan_group(PROTOCOLS[req.species]["rabies"], req,
                   [r for r in req.records if r.vaccine == "rabies"], as_of),
    ]

    return ScheduleResult(
        species=req.species,
        species_label=SPECIES_LABELS[req.species],
        pet_name=req.pet_name,
        birth_date=req.birth_date,
        as_of=as_of,
        age_days_today=(as_of - req.birth_date).days,
        records_complete=req.records_complete,
        horizon_days=req.horizon_days,
        groups=groups,
        warnings=top_warnings,
        policy=POLICY_DESCRIPTION,
    )
