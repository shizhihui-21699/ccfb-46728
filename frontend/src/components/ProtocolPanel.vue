<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api.js'

const protocols = ref(null)
const error = ref('')

onMounted(async () => {
  try {
    protocols.value = await api.protocols()
  } catch (e) {
    error.value = e.message
  }
})

function params(g) {
  const rows = []
  rows.push(['首免起始日龄', `${g.start_age_days} 天（约 ${Math.round(g.start_age_days / 7)} 周）`])
  if (g.maternal_block_end_days != null) {
    rows.push(['母源抗体窗口', `< ${g.maternal_block_end_days} 日龄的针次不计效`])
  }
  rows.push(['首免针数', `${g.primary_doses} 针`])
  if (g.interval_min_days != null) {
    rows.push(['间隔上下限', `${g.interval_min_days}–${g.interval_max_days} 天（推荐 ${g.interval_nominal_days}）`])
  }
  if (g.restart_gap_days != null) {
    rows.push(['漏打重启阈值', `距上一有效针 > ${g.restart_gap_days} 天重排`])
  }
  rows.push(['加强周期', `每 ${g.booster_interval_days} 天`])
  rows.push(['逾期宽限', `${g.booster_overdue_grace_days} 天`])
  return rows
}
</script>

<template>
  <section class="card">
    <div class="card-title">
      <span class="icon">📚</span>
      免疫程序参数（常见兽医指南）
      <span class="hint">由后端规则表驱动</span>
    </div>
    <div v-if="error" class="form-error">{{ error }}</div>
    <div v-else-if="!protocols" class="empty-mini">加载程序表中…</div>
    <div v-else class="proto-grid">
      <div v-for="(sp, key) in protocols.species" :key="key" class="proto-species">
        <div class="proto-species-head">
          <span>{{ key === 'dog' ? '🐶' : '🐱' }}</span>
          {{ sp.label }}免疫程序
        </div>
        <div v-for="(g, gkey) in sp.groups" :key="gkey" class="proto-group">
          <h4>{{ g.short_name }}</h4>
          <div class="proto-params">
            <template v-for="[k, v] in params(g)" :key="k">
              <div class="k">{{ k }}</div>
              <div class="v" v-html="v"></div>
            </template>
          </div>
          <p class="proto-desc">{{ g.description }}</p>
          <ul class="proto-refs">
            <li v-for="(ref, i) in g.references" :key="i">{{ ref }}</li>
          </ul>
        </div>
      </div>
    </div>
  </section>
</template>
