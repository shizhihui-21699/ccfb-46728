// 后端 API 封装。开发时经 Vite 代理 /api -> :8000；
// 生产由 FastAPI 同源托管 dist，直接使用相对路径即可。

async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  let body = null
  try {
    body = await res.json()
  } catch {
    body = null
  }
  if (!res.ok) {
    const detail = body?.detail
    const message = Array.isArray(detail)
      ? detail.map((d) => `${d.loc?.slice(1).join('.') || '参数'}: ${d.msg}`).join('；')
      : typeof detail === 'string'
        ? detail
        : `请求失败（${res.status}）`
    throw new Error(message)
  }
  return body
}

export const api = {
  health: () => request('/api/health'),
  protocols: () => request('/api/protocols'),
  schedule: (payload) => request('/api/schedule', { method: 'POST', body: JSON.stringify(payload) }),
  listPets: () => request('/api/pets'),
  createPet: (payload) => request('/api/pets', { method: 'POST', body: JSON.stringify(payload) }),
  getPet: (id) => request(`/api/pets/${id}`),
  appendRecord: (id, record) =>
    request(`/api/pets/${id}/records`, { method: 'POST', body: JSON.stringify(record) }),
  deletePet: (id) => request(`/api/pets/${id}`, { method: 'DELETE' }),
}

// ---------------------------------------------------------------------------
// 日期 / 展示辅助
// ---------------------------------------------------------------------------

const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

export function parseDate(s) {
  if (!s) return null
  const [y, m, d] = s.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function todayISO() {
  const d = new Date()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${d.getFullYear()}-${m}-${day}`
}

export function prettyDate(s) {
  const d = parseDate(s)
  if (!d) return s
  return `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日`
}

export function shortDate(s) {
  const d = parseDate(s)
  if (!d) return s
  return `${d.getMonth() + 1}/${d.getDate()}`
}

export function weekday(s) {
  const d = parseDate(s)
  return d ? WEEKDAYS[d.getDay()] : ''
}

export function fullDateWithWeek(s) {
  return `${prettyDate(s)} · ${weekday(s)}`
}

export function ageText(days) {
  if (days == null || days < 0) return '—'
  if (days < 30) return `${days} 日龄`
  const months = Math.floor(days / 30)
  const rem = days % 30
  if (months < 12) return `${months} 个月${rem ? `零 ${rem} 天` : ''}`
  const years = Math.floor(months / 12)
  const ml = months % 12
  return `${years} 岁${ml ? ` ${ml} 个月` : ''}`
}

// 计划针角色 / 状态 -> 中文标签与样式 key
export const ROLE_META = {
  primary: { label: '有效首免针', cls: 'role-primary' },
  primary_advisory: { label: '母源期程序针·不计效', cls: 'role-advisory' },
  booster: { label: '年度加强', cls: 'role-booster' },
  booster_restart: { label: '逾期补种·重新接种', cls: 'role-restart' },
}

export const STATUS_META = {
  scheduled: { label: '按计划', cls: 'st-scheduled' },
  due_today: { label: '今日可接种', cls: 'st-today' },
  overdue: { label: '已超间隔上限', cls: 'st-overdue' },
  overdue_grace: { label: '逾期宽限内', cls: 'st-grace' },
  restart_makeup: { label: '超期·重新接种', cls: 'st-restart' },
  advisory: { label: '不计有效针数', cls: 'st-advisory' },
}

export const STATE_META = {
  not_started: { label: '尚未开始有效首免', cls: 'state-none' },
  in_progress: { label: '首免进行中', cls: 'state-progress' },
  complete: { label: '首免完成·年度加强中', cls: 'state-done' },
  restarted: { label: '漏打重启·重排程序', cls: 'state-restart' },
}

export const SPECIES_META = {
  dog: { label: '犬', emoji: '🐶', core: '犬核心联苗（四联/六联）' },
  cat: { label: '猫', emoji: '🐱', core: '猫三联（FPV/FHV/FCV）' },
}
