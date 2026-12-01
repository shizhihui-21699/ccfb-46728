<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import ScheduleResult from './components/ScheduleResult.vue'
import ProtocolPanel from './components/ProtocolPanel.vue'
import PetList from './components/PetList.vue'
import { api, todayISO } from './api.js'

const DEMO_AS_OF = '2026-12-02'

const form = reactive({
  pet_name: '',
  species: 'dog',
  birth_date: '',
  as_of: todayISO(),
  records_complete: true, // true=记录完整可信；false=外地转入不全（保守排程）
  records: [{ vaccine: 'core', date: '', note: '' }],
})

const result = ref(null)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const okMsg = ref('')

const pets = ref([])
const activePetId = ref(null)
const busyId = ref(null)
const healthOk = ref(null)
const resultAnchor = ref(null)

const EXAMPLES = [
  {
    key: 'puppy',
    label: '🐶 幼犬首免（43日龄）',
    preset: {
      species: 'dog',
      birth_date: '2026-10-20',
      as_of: DEMO_AS_OF,
      records_complete: true,
      records: [],
    },
  },
  {
    key: 'kitten',
    label: '🐱 幼猫·母源期针无效',
    preset: {
      species: 'cat',
      birth_date: '2026-08-01',
      as_of: DEMO_AS_OF,
      records_complete: true,
      records: [
        { vaccine: 'core', date: '2026-09-05', note: '宠物店打的第一针' },
        { vaccine: 'core', date: '2026-11-10', note: '第二针（日期存疑）' },
        { vaccine: 'core', date: '2026-11-25', note: '最近一次接种' },
      ],
    },
  },
  {
    key: 'missed',
    label: '⏰ 漏打60天·重启',
    preset: {
      species: 'dog',
      birth_date: '2025-01-01',
      as_of: DEMO_AS_OF,
      records_complete: true,
      records: [{ vaccine: 'core', date: '2026-10-03', note: '首免第1针后未再来' }],
    },
  },
  {
    key: 'rabies',
    label: '💉 狂犬逾期92天',
    preset: {
      species: 'dog',
      birth_date: '2024-01-01',
      as_of: DEMO_AS_OF,
      records_complete: true,
      records: [{ vaccine: 'rabies', date: '2025-09-01', note: '去年狂犬疫苗' }],
    },
  },
  {
    key: 'transfer',
    label: '📦 外地转入·记录不全',
    preset: {
      species: 'cat',
      birth_date: '2026-06-01',
      as_of: DEMO_AS_OF,
      records_complete: false,
      records: [
        { vaccine: 'core', date: '2026-09-01', note: '外地免疫本，针次不清' },
        { vaccine: 'rabies', date: '2026-10-01', note: '有狂犬证但信息不全' },
      ],
    },
  },
]

function addRecord() {
  form.records.push({ vaccine: form.species === 'cat' ? 'core' : 'core', date: '', note: '' })
}

function removeRecord(i) {
  form.records.splice(i, 1)
  if (!form.records.length) form.records.push({ vaccine: 'core', date: '', note: '' })
}

function buildPayload() {
  return {
    species: form.species,
    birth_date: form.birth_date,
    pet_name: form.pet_name || null,
    records: form.records
      .filter((r) => r.date)
      .map((r) => ({ vaccine: r.vaccine, date: r.date, note: r.note || '' })),
    records_complete: form.records_complete,
    as_of: form.as_of || todayISO(),
    horizon_days: 730,
  }
}

async function generate() {
  error.value = ''
  okMsg.value = ''
  if (!form.birth_date) {
    error.value = '请先选择宠物的出生日期（计算日龄与首免窗口的必需信息）。'
    return
  }
  if (!form.as_of) form.as_of = todayISO()
  loading.value = true
  try {
    result.value = await api.schedule(buildPayload())
    await nextTick()
    resultAnchor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (e) {
    error.value = e.message || '排程请求失败'
  } finally {
    loading.value = false
  }
}

async function applyExample(ex) {
  form.pet_name = form.pet_name || '示例宠物'
  form.species = ex.preset.species
  form.birth_date = ex.preset.birth_date
  form.as_of = ex.preset.as_of
  form.records_complete = ex.preset.records_complete
  form.records = ex.preset.records.map((r) => ({ ...r }))
  await generate()
}

async function savePet() {
  error.value = ''
  okMsg.value = ''
  if (!form.birth_date) {
    error.value = '请先填写出生日期再保存档案。'
    return
  }
  saving.value = true
  try {
    const pet = await api.createPet(buildPayload())
    result.value = pet.schedule
    activePetId.value = pet.id
    okMsg.value = `档案已保存（编号 ${pet.id}）。后续可在左侧档案列表中载入，或一键登记今日接种。`
    await loadPets()
  } catch (e) {
    error.value = e.message || '保存失败'
  } finally {
    saving.value = false
  }
}

async function loadPets() {
  try {
    const data = await api.listPets()
    pets.value = data.pets ?? []
  } catch {
    pets.value = []
  }
}

async function loadPet(id) {
  error.value = ''
  okMsg.value = ''
  try {
    const pet = await api.getPet(id)
    form.pet_name = pet.pet_name || ''
    form.species = pet.species
    form.birth_date = pet.birth_date
    form.records_complete = pet.records_complete
    form.as_of = pet.schedule?.as_of || todayISO()
    form.records = (pet.records?.length
      ? pet.records
      : [{ vaccine: 'core', date: '', note: '' }]
    ).map((r) => ({ vaccine: r.vaccine, date: r.date, note: r.note || '' }))
    result.value = pet.schedule
    activePetId.value = id
    await nextTick()
    resultAnchor.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (e) {
    error.value = e.message
  }
}

async function registerRecord({ id, vaccine }) {
  busyId.value = id + vaccine
  error.value = ''
  try {
    const updated = await api.appendRecord(id, {
      vaccine,
      date: todayISO(),
      note: '前台接种登记',
    })
    await loadPets()
    if (activePetId.value === id) {
      result.value = updated.schedule
      form.records = updated.records.map((r) => ({ ...r }))
      form.as_of = updated.schedule?.as_of || todayISO()
    }
    okMsg.value = `已登记今日${vaccine === 'rabies' ? '狂犬' : '核心'}接种，日程已按最新记录重算。`
  } catch (e) {
    error.value = e.message
  } finally {
    busyId.value = null
  }
}

async function removePet(id) {
  if (!window.confirm('确定删除该宠物档案及其记录吗？此操作不可撤销。')) return
  try {
    await api.deletePet(id)
    if (activePetId.value === id) activePetId.value = null
    await loadPets()
    okMsg.value = '档案已删除。'
  } catch (e) {
    error.value = e.message
  }
}

onMounted(async () => {
  api.health()
    .then(() => (healthOk.value = true))
    .catch(() => (healthOk.value = false))
  await loadPets()
})
</script>

<template>
  <header class="app-header">
    <div class="header-inner">
      <div class="brand-mark" aria-hidden="true">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor">
          <path d="M12 21s-7.5-4.9-9.7-9.2C.8 8.6 2.6 5 6.1 5c2 0 3.4 1.1 4.2 2.3h3.4C14.5 6.1 15.9 5 17.9 5c3.5 0 5.3 3.6 3.8 6.8C19.5 16.1 12 21 12 21z" opacity=".95"/>
          <circle cx="7.5" cy="11" r="1.6" fill="#0f766e"/>
          <circle cx="16.5" cy="11" r="1.6" fill="#0f766e"/>
        </svg>
      </div>
      <div class="brand-text">
        <h1>苗程 VetSchedule · 连锁宠物医院疫苗日程</h1>
        <div class="sub">犬猫首免程序 · 母源抗体判定 · 漏打重启 · 狂犬年度加强 · 转入保守排程</div>
      </div>
      <div class="header-status">
        <span class="status-dot" :class="healthOk === true ? 'ok' : healthOk === false ? 'bad' : ''"></span>
        {{ healthOk === true ? '后端服务正常' : healthOk === false ? '后端未连接' : '连接中…' }}
      </div>
    </div>
  </header>

  <main class="page">
    <div class="layout">
      <!-- 左列：录入 + 档案 -->
      <div class="col-form">
        <section class="card area-form">
          <div class="card-title">
            <span class="icon">🏥</span>
            前台录入
            <span class="hint">日期按公历自然日</span>
          </div>

          <div class="field">
            <label for="pet-name">宠物昵称</label>
            <input id="pet-name" class="input" v-model="form.pet_name" placeholder="如：豆豆 / 团子" maxlength="50" />
          </div>

          <div class="field">
            <label>宠物种类 <span style="color:var(--red)">*</span></label>
            <div class="seg">
              <button type="button" class="seg-btn" :class="{ active: form.species === 'dog' }" @click="form.species = 'dog'">
                <span class="emoji">🐶</span>犬（核心联苗 42 日龄起）
              </button>
              <button type="button" class="seg-btn" :class="{ active: form.species === 'cat' }" @click="form.species = 'cat'">
                <span class="emoji">🐱</span>猫三联 56 日龄起
              </button>
            </div>
          </div>

          <div class="row-2">
            <div class="field">
              <label for="birth">出生日期 <span style="color:var(--red)">*</span></label>
              <input id="birth" type="date" class="input" v-model="form.birth_date" />
            </div>
            <div class="field">
              <label for="asof">排程评估日</label>
              <input id="asof" type="date" class="input" v-model="form.as_of" />
            </div>
          </div>

          <label class="switch-row">
            <input type="checkbox" v-model="form.records_complete" :true-value="false" :false-value="true" />
            <span class="switch"></span>
            <span class="switch-text">
              <b>外地转入 · 免疫记录不全</b>
              <span>勾选后既往针次一律不采信，按最保守情况重排完整程序</span>
            </span>
          </label>

          <div class="field" style="margin-top: 14px; margin-bottom: 0">
            <label>已经打过的针（逐针录入，没有可留空）</label>
            <div class="records-editor">
              <div v-for="(r, i) in form.records" :key="i" class="rec-row">
                <select class="select" v-model="r.vaccine" aria-label="疫苗项目">
                  <option value="core">{{ form.species === 'cat' ? '猫三联' : '犬核心联苗' }}</option>
                  <option value="rabies">狂犬疫苗</option>
                </select>
                <input type="date" class="input" v-model="r.date" aria-label="接种日期" />
                <button type="button" class="icon-btn" title="删除该记录" @click="removeRecord(i)">✕</button>
                <input class="input input-rec-note" v-model="r.note" placeholder="备注：品牌 / 批号 / 来源 / 针次说明" maxlength="200" />
              </div>
            </div>
            <button type="button" class="btn btn-ghost" style="margin-top: 9px" @click="addRecord">＋ 添加一针记录</button>
          </div>

          <div class="field" style="margin-top: 16px; margin-bottom: 0">
            <label>典型场景示例（点击即填并出日程）</label>
            <div class="examples">
              <button v-for="ex in EXAMPLES" :key="ex.key" type="button" class="chip-btn" @click="applyExample(ex)">
                {{ ex.label }}
              </button>
            </div>
          </div>

          <div v-if="error" class="form-error" style="margin-top: 14px" role="alert">
            <span>⚠️</span><span>{{ error }}</span>
          </div>
          <div v-if="okMsg" class="form-ok" style="margin-top: 12px" role="status">✓ {{ okMsg }}</div>

          <div class="btn-row" style="margin-top: 16px">
            <button class="btn btn-primary" :disabled="loading" @click="generate">
              <span v-if="loading" class="spinner"></span>
              {{ loading ? '正在排程…' : '📅 生成接种日程' }}
            </button>
            <button class="btn btn-secondary" :disabled="saving || loading" @click="savePet">
              <span v-if="saving" class="spinner dark"></span>
              💾 保存为档案
            </button>
          </div>
        </section>

        <PetList
          class="area-pets"
          :pets="pets"
          :active-id="activePetId"
          :busy-id="busyId"
          @load="loadPet"
          @register="registerRecord"
          @remove="removePet"
        />
      </div>

      <!-- 右列：日程结果 + 程序表 -->
      <div class="col-result">
        <div ref="resultAnchor" class="area-result result-anchor">
          <ScheduleResult :result="result" />

          <section v-if="!result" class="card empty-state">
            <div class="big">🐾</div>
            <h3>录入宠物信息后，这里会排出后续每一针的日期</h3>
            <p>引擎依据常见兽医指南的免疫程序，自动处理日龄门槛、间隔上下限、母源抗体、漏打重启与年度加强。</p>
            <div class="rule-list">
              <div class="rule-item"><span class="n">1</span><span>犬核心联苗 42 日龄起、猫三联 56 日龄起；狂犬均满 90 日龄。</span></div>
              <div class="rule-item"><span class="n">2</span><span>首免连打 3 针，间隔 14–28 天（推荐 21 天），页面给出每针建议日与可接种窗口。</span></div>
              <div class="rule-item"><span class="n">3</span><span>母源抗体期内（犬 &lt;84 日龄、猫 &lt;112 日龄）的针次判定不计效，并自动补足有效针次。</span></div>
              <div class="rule-item"><span class="n">4</span><span>距上一有效针超过 42 天按漏打重启，重排完整首免。</span></div>
              <div class="rule-item"><span class="n">5</span><span>狂犬疫苗按 365 天年加强；逾期 30 天宽限内补打接续，超期按重新接种。</span></div>
              <div class="rule-item"><span class="n">6</span><span>外地转入记录不全时不采信旧记录，按最保守方案重排全套程序。</span></div>
            </div>
          </section>
        </div>

        <ProtocolPanel class="area-proto" />

        <p class="footer-note">
          苗程 VetSchedule · 规则引擎 <code>backend/app/scheduler.py</code> · 程序参数参照 WSAVA / AAHA / AAFP 指南及国内连锁医院通行免疫程序 · 实际接种请结合疫苗说明书与执业兽医判断
        </p>
      </div>
    </div>
  </main>
</template>

<style scoped>
.result-anchor { scroll-margin-top: 78px; min-width: 0; }
.input-rec-note { grid-column: 1 / -1; padding: 7px 10px !important; font-size: 0.82rem !important; }
</style>
