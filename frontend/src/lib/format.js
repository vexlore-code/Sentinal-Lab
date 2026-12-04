const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

// Times are shown as the wall clock of the incident's own offset, so the
// console reads the same for every viewer regardless of browser timezone.
export function clock(iso) {
  return iso ? iso.slice(11, 16) : '—'
}

export function dateShort(iso) {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${d} ${MONTHS[m - 1]} ${y}`
}

export function dateTime(iso) {
  if (!iso) return '—'
  const [, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${d} ${MONTHS[m - 1]}, ${clock(iso)}`
}

export function humanizeDates(text) {
  if (!text) return ''
  return text.replace(
    /\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:\d{2}|Z)?/g,
    (match) => dateTime(match),
  )
}

export function windowMinutes(window) {
  return Math.round((Date.parse(window.end) - Date.parse(window.start)) / 60000)
}

export function ratePercent(value) {
  return `${(value * 100).toFixed(value >= 0.01 ? 1 : 2)}%`
}

export function percent(value, digits = 1) {
  return `${(value * 100).toFixed(digits)}%`
}

export function times(value) {
  if (!Number.isFinite(value)) return '—'
  if (value > 0 && value < 0.01) return '< 0.01×'
  const digits = value >= 100 ? 0 : value >= 10 ? 1 : 2
  return `${Number(value.toFixed(digits))}×`
}

export function percentSmall(value) {
  if (value > 0 && value < 0.0001) return '< 0.01%'
  return `${(value * 100).toFixed(value >= 0.01 ? 1 : 2)}%`
}

export function count(value) {
  return Math.round(value).toLocaleString('en-US')
}

export function authorName(email) {
  return email ? email.split('@')[0] : 'unknown'
}

export function slugToSentence(slug) {
  if (!slug) return ''
  const words = slug.replace(/[-_]+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export function fieldShort(field) {
  if (!field) return 'configuration'
  const parts = field.split('.')
  return parts[parts.length - 1]
}

export function minutesNote(minutes) {
  if (minutes == null) return null
  const m = Math.max(1, Math.round(minutes))
  if (m < 120) return `${m} min`
  if (m < 2880) return `${Math.round(m / 60)} h`
  return `${Math.round(m / 1440)} days`
}

function splitTopLevel(text) {
  const out = []
  let depth = 0
  let quote = null
  let current = ''
  for (const ch of text) {
    if (quote) {
      current += ch
      if (ch === quote) quote = null
      continue
    }
    if (ch === "'" || ch === '"') {
      quote = ch
      current += ch
      continue
    }
    if (ch === '{' || ch === '[' || ch === '(') depth += 1
    if (ch === '}' || ch === ']' || ch === ')') depth -= 1
    if (ch === ',' && depth === 0) {
      out.push(current)
      current = ''
      continue
    }
    current += ch
  }
  if (current.trim()) out.push(current)
  return out
}

function unquote(value) {
  return value.trim().replace(/^['"]/, '').replace(/['"]$/, '')
}

// Evidence details arrive as text with a Python-style dict at the end, for
// example "some_metric=4260 labels={'k': 'v'}". Split off the labels so they
// can be shown as chips instead of a raw dict.
export function parseDetail(detail) {
  const text = detail || ''
  let base = text
  const pairs = []

  const brace = text.indexOf('{')
  if (brace >= 0) {
    const end = text.lastIndexOf('}')
    if (end > brace) {
      base = text.slice(0, brace).trim()
      const inner = text.slice(brace + 1, end)
      for (const token of splitTopLevel(inner)) {
        const colon = token.indexOf(':')
        if (colon < 0) continue
        const key = unquote(token.slice(0, colon))
        const value = unquote(token.slice(colon + 1))
        if (key) pairs.push({ key, value })
      }
    }
  }

  const inline = []
  base = base.replace(/([A-Za-z_][\w.]*)=([^\s]+)/g, (_match, key, value) => {
    inline.push({ key, value: unquote(value) })
    return ''
  })
  base = base
    .replace(/\blabels?\s*=\s*$/i, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/[:\s]+$/, '')
    .trim()

  let metric = null
  const metricIndex = inline.findIndex(
    (pair) => pair.key.includes('_') && /^-?\d+(\.\d+)?$/.test(pair.value),
  )
  if (metricIndex >= 0 && base === '') {
    metric = inline.splice(metricIndex, 1)[0]
  }

  return { lead: base, metric, pairs: [...inline, ...pairs] }
}
