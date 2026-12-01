<script setup>
import { computed } from 'vue'
import {
  ROLE_META,
  STATUS_META,
  STATE_META,
  ageText,
  fullDateWithWeek,
  shortDate,
  weekday,
} from '../api.js'

const props = defineProps({
  result: { type: Object, default: null },
})

const groups = computed(() => props.result?.groups ?? [])

function roleMeta(role) {
  return ROLE_META[role] ?? { label: role, cls: 'role-primary' }
}
function statusMeta(status) {
  return STATUS_META[status] ?? { label: status, cls: 'st-scheduled' }
}
function stateMeta(state) {
  return STATE_META[state] ?? { label: state, cls: 'state-none' }
}

function cardClass(dose) {
  return {
    'is-advisory': dose.role === 'primary_advisory',
    'is-overdue': dose.status === 'overdue' || dose.status === 'overdue_grace',
    'is-restart': dose.status === 'restart_makeup' || dose.role === 'booster_restart',
    'is-today': dose.status === 'due_today',
  }
}

function dateParts(s) {
  // "2027-01-13" -> { md: "1/13"? } 用 MM/DD 大字 + 年月
  const [y, m, d] = s.split('-')
  return { md: `${Number(m)}/${Number(d)}`, ym: `${y}年${Number(m)}月`, wd: weekday(s) }
}
</script>

<template>
  <div v-if="result" class="result-wrap">
    <!-- 顶部告警（保守排程等） -->
    <div v-for="(w, i) in result.warnings" :key="'w' + i" class="banner banner-warn" style="margin-bottom: 14px">
      <span aria-hidden="true">⚠️</span>
      <span>{{ w }}</span>
    </div>

    <!-- 概要 -->
    <section class="card" style="margin-bottom: 18px">
      <div class="summary-strip">
        <div class="stat">
          <div class="k">宠物</div>
          <div class="v">{{ result.pet_name || '未命名' }} · {{ result.species_label }}</div>
        </div>
        <div class="stat">
          <div class="k">出生日期 / 今龄</div>
          <div class="v" style="font-size: .92rem">
            {{ result.birth_date }}<br />{{ result.age_label }}
          </div>
        </div>
        <div class="stat">
          <div class="k">排程评估日</div>
          <div class="v" style="font-size: .92rem">{{ result.as_of }}<br />{{ weekday(result.as_of) }}</div>
        </div>
        <div class="stat">
          <div class="k">记录可信度</div>
          <div class="v" style="font-size: .92rem">
            <span :style="{ color: result.records_complete ? 'var(--green)' : 'var(--amber)' }">
              {{ result.records_complete ? '完整可信' : '不全·保守排程' }}
            </span>
          </div>
        </div>
      </div>
    </section>

    <!-- 每个疫苗项目 -->
    <section v-for="g in groups" :key="g.vaccine" class="card" style="margin-bottom: 18px">
      <div class="group-head">
        <h3>{{ g.name }}</h3>
        <span class="badge" :class="stateMeta(g.state).cls">{{ stateMeta(g.state).label }}</span>
      </div>
      <p class="group-desc">
        要求有效首免 {{ g.required_primary }} 针 · 当前有效 {{ g.effective_done }} 针 ·
        录入记录 {{ g.total_records }} 条 · 重启事件 {{ g.restart_count }} 次
      </p>

      <div v-if="g.notes.length" class="group-notes">
        <div v-for="(n, i) in g.notes" :key="'n' + i" class="note-line">{{ n }}</div>
      </div>

      <div class="timeline">
        <article v-for="(d, i) in g.doses" :key="g.vaccine + i" class="dose-card" :class="cardClass(d)">
          <div class="date-tile">
            <div class="md">{{ dateParts(d.date).md }}</div>
            <div class="ym">{{ dateParts(d.date).ym }}</div>
            <div class="wd">{{ dateParts(d.date).wd }}</div>
          </div>
          <div class="dose-body">
            <div class="dose-title-row">
              <span class="dose-title">{{ d.title }}</span>
              <span class="badge" :class="roleMeta(d.role).cls">{{ roleMeta(d.role).label }}</span>
              <span class="badge" :class="statusMeta(d.status).cls">{{ statusMeta(d.status).label }}</span>
            </div>
            <div class="dose-meta">
              <span>接种日龄：<b>{{ ageText(d.age_days) }}</b></span>
              <span v-if="d.earliest && d.latest">
                可接种窗口：<b>{{ shortDate(d.earliest) }} ~ {{ shortDate(d.latest) }}</b>
              </span>
              <span v-else-if="d.earliest">最早：<b>{{ shortDate(d.earliest) }}</b></span>
              <span v-if="d.counts">计入有效针数</span>
              <span v-else style="color: var(--amber)">该针不满足有效性规则，不计入</span>
            </div>
            <div
              v-for="(w, j) in d.warnings"
              :key="'dw' + j"
              class="dose-warn"
              :class="{ red: d.status === 'overdue' || d.status === 'restart_makeup' }"
            >
              <span aria-hidden="true">•</span><span>{{ w }}</span>
            </div>
          </div>
        </article>
      </div>

      <!-- 历史记录判定 -->
      <div v-if="g.evaluations.length" class="eval-block">
        <h4>已录入针次的有效性判定（{{ g.evaluations.length }} 条）</h4>
        <div v-for="(e, i) in g.evaluations" :key="'e' + i" class="eval-row">
          <div class="eval-date">{{ e.date }}<br /><span style="font-weight:500;color:var(--fg-mute);font-size:.74rem">日龄 {{ e.age_days }}</span></div>
          <div class="eval-reasons">
            <template v-if="e.valid">
              <span class="ok-text">✓ 通过日龄 / 母源抗体 / 记录可信度校验，计入有效针次</span>
            </template>
            <template v-else>
              <span v-for="(r, j) in e.reasons" :key="j" class="bad-text">✗ {{ r }}</span>
            </template>
            <span v-if="e.note" style="color: var(--fg-mute)">备注：{{ e.note }}</span>
          </div>
          <span class="badge" :class="e.valid ? 'role-primary' : 'st-overdue'">
            {{ e.valid ? '有效' : '不计入' }}
          </span>
        </div>
      </div>
    </section>

    <details class="card guide-details">
      <summary>📋 排程规则与指南依据（本系统如何计算）</summary>
      <div style="margin-top: 12px; display: grid; gap: 8px">
        <div v-for="(r, i) in result.policy.rules" :key="'r' + i" class="note-line">{{ r }}</div>
        <p class="group-desc" style="margin-top: 6px">{{ result.policy.date_convention }}</p>
      </div>
    </details>
  </div>
</template>
