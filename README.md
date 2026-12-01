# 苗程 VetSchedule · 连锁宠物医院疫苗接种日程系统

Python（FastAPI）后端 + Vue 3（Vite）前端。前台录入宠物种类、出生日期和已打针记录，
系统按常见兽医指南的免疫程序，排出后续每一针的建议日期与可接种窗口。

## 需求规则 → 实现位置

| # | 业务难点 | 规则（本系统的确定性口径） | 代码位置 | 测试 |
|---|---------|--------------------------|---------|------|
| R1 | 幼犬/幼猫首免日龄不同 | 犬核心联苗 **42 日龄**（6 周）起；猫三联 **56 日龄**（8 周）起；狂犬犬猫均 **90 日龄**（3 月龄）起 | `backend/app/guidelines.py`（`DOG_CORE` / `CAT_CORE` / `RABIES`） | `test_dog_and_cat_have_different_first_age_and_fresh_schedule` |
| R2 | 首免连打几针 + 间隔上下限 | 核心首免 **3 针**，相邻间隔 **14–28 天**，推荐 **21 天**；每针输出建议日与 `[上针+min, 上针+max]` 窗口 | `scheduler.py` `plan_group()` 续排/新排分支 | 同上 + `test_maternal_and_too_early_records...` |
| R3 | 母源抗体期内打的针不算数 | 犬 **<84 日龄**（约 12 周）、猫 **<112 日龄**（约 16 周）的核心针判定无效（`maternal_antibody`）；历史记录不计入有效针数，未来计划中落在窗口内的针标为「指南程序针·不计效」并自动向后补足 3 针**有效**首免 | `scheduler.py` `_is_countable()`（历史记录与未来计划共用同一判定） | `test_dog_newborn_countable_series...`、`test_maternal_and_too_early_records...`、`test_only_maternal_records...` |
| R4 | 漏打超过一定天数重新开始 | 距上一**有效**针 > **42 天**（间隔上限 28 + 宽限 14）→ 首免课程作废，从当天重排完整 3 针；历史记录之间的超长间隔同样分段重启；恰好 42 天不重启但标记逾期 | `plan_group()` 课程分段 + 评估日逾期判定 | `test_record_gap_beyond_restart...`、`test_planning_time_lapse...`、`test_restart_boundary_exactly_42...`、`test_43_days_past_threshold...` |
| R5 | 狂犬疫苗按年加强 | 狂犬首免满 90 日龄 1 针，之后每 **365 天**加强；到期后 **30 天宽限**内补打按加强接续（评估日=今天）；超过宽限按重新接种（`booster_restart`）并重算年度周期。核心首免完成后同样接 365 天加强链 | `_plan_annual_chain()` | `test_rabies_annual_booster_upcoming`、`..._within_grace...`、`..._beyond_grace...`、`test_completed_core_series...` |
| R6 | 外地转入记录不全按最保守排 | 请求 `records_complete=false` 时，所有既往记录标记 `transfer_incomplete` 且一律不采信，犬/猫核心与狂犬均从评估日（年龄门槛满足时即今天）重排完整程序，顶部给出保守策略告警 | `build_schedule()` + `evaluate_records(trust=False)` | `test_incomplete_transfer_records_...` + 浏览器冒烟 |

> 所有常量集中在 `guidelines.py`，医院可按所用疫苗说明书或当地防疫要求调整
> （例如把狂犬改成 3 年疫苗、把间隔改成 21±7 等），引擎与前端程序表自动跟随。

## 目录结构

```
workspace/
├── README.md
├── start.sh                 # 一键：建 venv、装依赖、构建前端、启动服务
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── app/
│   │   ├── guidelines.py    # 免疫程序参数表 + 指南依据（纯数据）
│   │   ├── scheduler.py     # 排程引擎（纯标准库，可独立测试）
│   │   ├── store.py         # 宠物档案 JSON 存储（可换数据库）
│   │   └── main.py          # FastAPI 路由 / Pydantic 校验 / 托管 dist
│   └── tests/               # 22 个 pytest 用例（引擎规则 + API/CRUD）
└── frontend/
    ├── package.json / vite.config.js
    ├── public/favicon.svg
    └── src/
        ├── main.js / App.vue
        ├── api.js           # API 封装 + 日期/状态文案
        ├── style.css
        └── components/
            ├── ScheduleResult.vue  # 日程时间线 + 历史针次有效性判定
            ├── ProtocolPanel.vue  # 程序参数与指南依据
            └── PetList.vue        # 档案列表 / 一键登记今日接种
```

## 快速开始

### 方式一：一键启动（推荐）

```bash
./start.sh
# 浏览器打开 http://127.0.0.1:8000
```

脚本会创建根目录 `.venv`、安装后端依赖、安装并构建前端，然后以 FastAPI
单进程同时提供 API 与 `frontend/dist` 静态页面。

### 方式二：前后端分离开发

```bash
# 后端（终端 1）
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd backend
../.venv/bin/uvicorn app.main:app --reload --port 8000

# 前端（终端 2）
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173 ，/api 自动代理到 8000
```

### 运行测试

```bash
.venv/bin/python -m pytest backend/tests -q
# 或 cd backend && ../.venv/bin/python -m pytest
```

## API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| GET | `/api/protocols` | 全部程序参数与指南依据（前端程序表面板数据源） |
| POST | `/api/schedule` | 无状态排程：入参宠物信息 + 记录，返回完整日程 |
| POST | `/api/pets` | 建档（同时保存日程快照） |
| GET | `/api/pets` | 档案列表（含下一针对摘要） |
| GET | `/api/pets/{id}` | 档案详情（含日程） |
| POST | `/api/pets/{id}/records` | 登记一次实际接种（以接种日为评估日重算） |
| DELETE | `/api/pets/{id}` | 删除档案 |

排程请求示例（外地转入、记录不全 → 最保守重排）：

```bash
curl -X POST http://127.0.0.1:8000/api/schedule \
  -H 'Content-Type: application/json' \
  -d '{
    "species": "cat",
    "birth_date": "2026-06-01",
    "as_of": "2026-12-02",
    "records_complete": false,
    "records": [
      {"vaccine": "core", "date": "2026-09-01", "note": "外地免疫本"},
      {"vaccine": "rabies", "date": "2026-10-01"}
    ]
  }'
```

返回的每个计划针包含：`date`（建议日期）、`role`（`primary` /
`primary_advisory` / `booster` / `booster_restart`）、`counts`（是否计入有效
针数）、`status`（`scheduled` / `due_today` / `overdue` / `overdue_grace` /
`restart_makeup` / `advisory`）、`earliest`/`latest`（可接种窗口）、
`age_days` 与 `warnings`；`groups[].evaluations` 给出每条历史记录的有效性
判定与原因码；`timeline` 为跨项目按日期合并的时间线。

## 前端页面能力

- 前台录入：昵称、犬/猫切换（按钮上直接标注不同首免日龄）、出生日期、
  评估日（默认今天，可回溯演示）、「外地转入记录不全」保守开关、
  逐针记录编辑器（项目/日期/备注，可增删）。
- 五个一键典型场景：幼犬 43 日龄首免（含母源期参考针）、幼猫母源针
  无效续排、漏打 60 天重启、狂犬逾期 92 天重新接种、外地转入不全保守排程。
- 结果页：保守告警、概要统计、按疫苗项目分组的时间线卡片
  （日期砖 + 针次/角色/状态徽章 + 日龄 + 窗口 + 警示）、历史针次逐条
  有效性判定、规则与指南依据折叠说明、完整程序参数表。
- 档案：保存/载入/删除；在档案上一键「登记今日核心针/狂犬针」，
  后端追加记录并以接种日重算日程，列表下一针对摘要同步更新。
- 响应式：≥1024px 左录入右日程双栏（录入卡片吸顶），窄屏单列并按
  录入 → 日程 → 程序表 → 档案排序；390px 宽度无横向溢出（已用
  Playwright + 系统 Chrome 实测）。

## 免疫程序依据

参数采用常见兽医指南与国内连锁医院通行程序：WSAVA/AAHA 犬疫苗指南、
AAFP 猫疫苗指南（核心首免 6–8 周龄起始、每 2–4 周一次至 ≥16 周龄）、
国内犬四联/六联 42 日龄起间隔 21 天连打 3 针、猫三联 56 日龄起
（经典 8/12/16 周）、狂犬满 3 月龄接种并按年加强。母源抗体窗口按
犬约 12 周、猫约 16 周的行业经验取确定性日龄阈值，作为本系统的
业务判定口径。**实际接种请结合所用疫苗说明书、宠物个体情况与执业兽医判断。**

## 后续可演进

- `store.py` 的 JSON 存储替换为 PostgreSQL/SQLAlchemy（接口已隔离）；
- 增加门店/员工/权限与操作审计、疫苗批号与有效期、接种知情同意书；
- 接入短信/企业微信到诊提醒（按 `timeline` 日期触发）；
- 支持 3 年狂犬/核心加强苗、多疫苗联合接种（联苗已按 `core` 聚合）、
  院内自定义程序模板。
