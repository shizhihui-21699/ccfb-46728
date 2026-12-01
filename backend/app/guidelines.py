"""免疫程序参数表（常见兽医指南 / 国内连锁医院通行程序）。

所有排程规则都由本表驱动，引擎不硬编码任何日龄/间隔常量，
医院可按本院采用的疫苗说明书或当地畜牧兽医要求调整。

参考依据（程序参数的行业惯例来源）：
- WSAVA《犬猫疫苗接种指南》：幼犬核心苗 6–8 周龄起始，每 2–4 周一次，
  末针不早于 16 周龄；幼猫核心三联 6–8 周龄起始，每 2–4 周一次至 ≥16 周龄。
- AAHA 犬疫苗指南 / AAFP 猫疫苗指南：核心免疫首免系列通常 3 针，
  间隔 2–4 周；狂犬疫苗按法规与疫苗有效期加强（本系统按需求统一按年加强）。
- 国内常见连锁宠物医院程序：
  * 犬四联/六联（犬瘟热 CDV、犬细小 CPV、犬腺病毒 CAV-2 等核心抗原）
    42 日龄（6 周）起首免，每针间隔 21 天左右（允许 14–28 天），连打 3 针；
  * 猫三联（猫泛白细胞减少症 FPV、猫疱疹病毒 FHV-1、猫杯状病毒 FCV）
    56 日龄（8 周）起首免，间隔 21–28 天，连打 3 针（经典 8/12/16 周）；
  * 狂犬病疫苗 90 日龄（3 月龄）以上方可首免，之后每 365 天加强一次。

母源抗体（MDA）说明：
  幼犬母源抗体对核心苗的干扰通常持续到约 12 周龄（84 日），
  幼猫可到约 16 周龄（112 日）。在此日龄之前接种的核心苗可能被
  母源抗体中和而不产生有效免疫——按本系统业务规则，这类针次
  标记为 ``maternal_antibody`` 无效记录，不计入首免完成针数。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SpeciesKey = Literal["dog", "cat"]
GroupKey = Literal["core", "rabies"]


@dataclass(frozen=True)
class ProgramSpec:
    """单个疫苗项目（核心联苗 / 狂犬）的免疫程序参数。"""

    key: GroupKey
    name: str
    short_name: str
    kind: Literal["series", "annual"]
    # 首免最小日龄（低于该日龄接种的针次一律不计）
    start_age_days: int
    # 母源抗体干扰窗口截止日龄：接种日龄 < 该值的核心针不计入有效针次；
    # None 表示该项目不适用母源抗体规则（如狂犬疫苗靠 3 月龄日龄门槛控制）。
    maternal_block_end_days: int | None = None
    # 首免连打针数（series）；annual 项目首免仅 1 针
    primary_doses: int = 1
    # 相邻针次间隔上下限（天）与推荐间隔
    interval_min_days: int | None = None
    interval_max_days: int | None = None
    interval_nominal_days: int | None = None
    # 漏打重启阈值：距上一有效针超过该天数，首免系列推倒重排
    restart_gap_days: int | None = None
    # 完成首免后的加强周期（天），狂犬为 365（按年加强）
    booster_interval_days: int = 365
    # 加强针逾期宽限（天）：宽限期内补打仍按加强接续；超过则按重新首免处理
    booster_overdue_grace_days: int = 30
    # 年度加强针可略提前的容差（天），用于展示可接种窗口
    annual_early_tolerance_days: int = 14
    # 程序说明（展示给前台/医生）
    description: str = ""
    # 指南依据条目
    references: tuple[str, ...] = field(default_factory=tuple)

    @property
    def has_interval_bounds(self) -> bool:
        return self.interval_min_days is not None and self.interval_max_days is not None


DOG_CORE = ProgramSpec(
    key="core",
    name="犬核心联苗（四联/六联：犬瘟热·细小·腺病毒等）",
    short_name="犬核心联苗",
    kind="series",
    start_age_days=42,  # 6 周龄
    maternal_block_end_days=84,  # 约 12 周龄
    primary_doses=3,
    interval_min_days=14,
    interval_max_days=28,
    interval_nominal_days=21,
    restart_gap_days=42,  # 上限 28 + 漏打宽限 14
    booster_interval_days=365,
    booster_overdue_grace_days=30,
    description=(
        "幼犬 42 日龄起首免，连续接种 3 针，每针间隔 14–28 天（推荐 21 天）；"
        "母源抗体期（<84 日龄）内接种的针次不计入有效针数；"
        "距上一有效针超过 42 天视为漏打，首免程序重新开始；"
        "完成后每 365 天加强 1 针。"
    ),
    references=(
        "WSAVA 犬猫疫苗接种指南：幼犬核心苗 6–8 周龄起始，间隔 2–4 周，末针 ≥16 周龄",
        "AAHA 犬疫苗接种指南：核心首免系列 3 针、间隔 2–4 周",
        "国内连锁宠物医院通行程序：42 日龄起、间隔 21 天、连打 3 针",
    ),
)

CAT_CORE = ProgramSpec(
    key="core",
    name="猫核心三联（猫瘟 FPV·猫鼻支 FHV-1·猫杯状 FCV）",
    short_name="猫三联",
    kind="series",
    start_age_days=56,  # 8 周龄
    maternal_block_end_days=112,  # 约 16 周龄
    primary_doses=3,
    interval_min_days=14,
    interval_max_days=28,
    interval_nominal_days=21,
    restart_gap_days=42,
    booster_interval_days=365,
    booster_overdue_grace_days=30,
    description=(
        "幼猫 56 日龄（8 周）起首免，连续接种 3 针，每针间隔 14–28 天"
        "（经典 8/12/16 周程序取 28 天间隔）；母源抗体期（<112 日龄）内"
        "接种的针次不计入有效针数；距上一有效针超过 42 天视为漏打，"
        "首免程序重新开始；完成后每 365 天加强 1 针。"
    ),
    references=(
        "AAFP/WSAVA 猫疫苗指南：幼猫核心三联 6–8 周龄起始，每 2–4 周一次至 ≥16 周龄",
        "国内通行猫三联程序：56 日龄起，间隔 21–28 天，共 3 针",
    ),
)

RABIES = ProgramSpec(
    key="rabies",
    name="狂犬病疫苗",
    short_name="狂犬疫苗",
    kind="annual",
    start_age_days=90,  # 3 月龄
    maternal_block_end_days=None,
    primary_doses=1,
    booster_interval_days=365,  # 按年加强
    booster_overdue_grace_days=30,
    annual_early_tolerance_days=14,
    description=(
        "犬猫均须满 90 日龄（3 月龄）方可首免狂犬疫苗；之后每 365 天加强 1 针"
        "（按年加强）。到期后 30 天宽限期内补打按年度加强接续；超过宽限"
        "按重新接种处理，接种日起重新计算年度周期。"
    ),
    references=(
        "《中华人民共和国动物防疫法》及犬只狂犬病免疫要求：犬只满 3 月龄接种狂犬疫苗",
        "常见兽医指南：狂犬疫苗按疫苗说明书有效期加强，本系统按业务要求统一为 365 天",
    ),
)

PROTOCOLS: dict[SpeciesKey, dict[GroupKey, ProgramSpec]] = {
    "dog": {"core": DOG_CORE, "rabies": RABIES},
    "cat": {"core": CAT_CORE, "rabies": RABIES},
}

SPECIES_LABELS: dict[SpeciesKey, str] = {"dog": "犬", "cat": "猫"}

# 排程展开的默认视野（天）：把年度加强针也铺到页面上
DEFAULT_HORIZON_DAYS = 730


def get_spec(species: str, group: str) -> ProgramSpec:
    if species not in PROTOCOLS:
        raise ValueError(f"未知种类: {species!r}，支持 dog / cat")
    if group not in PROTOCOLS[species]:
        raise ValueError(f"未知疫苗项目: {group!r}，支持 core / rabies")
    return PROTOCOLS[species]["core" if group == "core" else "rabies"]


def protocol_public_dict() -> dict:
    """返回可序列化给前端的程序表。"""
    out: dict[str, object] = {"species": {}}
    for sp_key, groups in PROTOCOLS.items():
        out["species"][sp_key] = {
            "label": SPECIES_LABELS[sp_key],
            "groups": {
                g_key: _spec_dict(spec) for g_key, spec in groups.items()
            },
        }
    out["default_horizon_days"] = DEFAULT_HORIZON_DAYS
    return out


def _spec_dict(spec: ProgramSpec) -> dict:
    return {
        "key": spec.key,
        "name": spec.name,
        "short_name": spec.short_name,
        "kind": spec.kind,
        "start_age_days": spec.start_age_days,
        "maternal_block_end_days": spec.maternal_block_end_days,
        "primary_doses": spec.primary_doses,
        "interval_min_days": spec.interval_min_days,
        "interval_max_days": spec.interval_max_days,
        "interval_nominal_days": spec.interval_nominal_days,
        "restart_gap_days": spec.restart_gap_days,
        "booster_interval_days": spec.booster_interval_days,
        "booster_overdue_grace_days": spec.booster_overdue_grace_days,
        "annual_early_tolerance_days": spec.annual_early_tolerance_days,
        "description": spec.description,
        "references": list(spec.references),
    }
