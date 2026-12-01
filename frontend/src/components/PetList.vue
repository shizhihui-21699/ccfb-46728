<script setup>
import { SPECIES_META, shortDate } from '../api.js'

defineProps({
  pets: { type: Array, default: () => [] },
  activeId: { type: String, default: null },
  busyId: { type: String, default: null },
})

const emit = defineEmits(['load', 'register', 'remove'])
</script>

<template>
  <section class="card">
    <div class="card-title">
      <span class="icon">🗂️</span>
      门店宠物档案
      <span class="hint">{{ pets.length }} 份</span>
    </div>

    <div v-if="!pets.length" class="empty-mini">
      还没有保存档案。填好左侧信息后点击「保存为档案」。
    </div>

    <div v-for="p in pets" :key="p.id" class="pet-item" :class="{ active: p.id === activeId }">
      <div class="pet-top">
        <div class="pet-avatar">{{ SPECIES_META[p.species]?.emoji ?? '🐾' }}</div>
        <div style="min-width: 0">
          <div class="pet-name">{{ p.pet_name }}</div>
          <div class="pet-sub">
            {{ SPECIES_META[p.species]?.label }} · 出生 {{ p.birth_date }} ·
            {{ p.record_count }} 条记录
            <span v-if="!p.records_complete" style="color: var(--amber)"> · 记录不全</span>
          </div>
        </div>
        <div class="pet-next">
          <template v-if="p.next_dose">
            <div class="d">{{ shortDate(p.next_dose.date) }}</div>
            <div class="t" :title="p.next_dose.title">{{ p.next_dose.title }}</div>
          </template>
          <div v-else class="pet-sub">暂无排程</div>
        </div>
      </div>
      <div class="pet-actions">
        <button class="btn btn-ghost" @click="emit('load', p.id)">📄 载入排程</button>
        <button
          class="btn btn-ghost"
          :disabled="busyId === p.id + 'core'"
          @click="emit('register', { id: p.id, vaccine: 'core' })"
        >
          {{ busyId === p.id + 'core' ? '登记中…' : '＋ 登记今日核心针' }}
        </button>
        <button
          class="btn btn-ghost"
          :disabled="busyId === p.id + 'rabies'"
          @click="emit('register', { id: p.id, vaccine: 'rabies' })"
        >
          {{ busyId === p.id + 'rabies' ? '登记中…' : '＋ 登记今日狂犬' }}
        </button>
        <button class="btn btn-danger-ghost" style="margin-left: auto" @click="emit('remove', p.id)">
          删除
        </button>
      </div>
    </div>
  </section>
</template>
