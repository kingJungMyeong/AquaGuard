import type { Forecast, Risk } from '../data/types'

export const riskLabels: Record<Risk, string> = {
  normal: '정상', caution: '주의', danger: '위험', unknown: '판단 보류',
}

export function formatDateTime(value: string) {
  const parts = new Intl.DateTimeFormat('ko-KR', {
    timeZone: 'Asia/Seoul', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(value))
  const fields = Object.fromEntries(parts.map(part => [part.type, part.value]))
  return `${fields.month}.${fields.day} ${fields.hour}:${fields.minute}`
}

export function chartPoints(farm: Forecast, observedAt: string) {
  const start = Date.parse(observedAt)
  return Array.from({ length: farm.method !== 'observed-only' ? 14 : 7 }, (_, index) => {
    const day = start + (index - 6) * 86_400_000
    const label = new Intl.DateTimeFormat('en-US', { timeZone: 'Asia/Seoul', month: 'numeric', day: 'numeric' }).format(day)
    return {
      date: label, observed: index < 7 ? farm.observed[index] ?? null : null,
      forecast: farm.method === 'observed-only' ? null : index === 6 ? farm.observed[6] ?? null : index >= 7 ? farm.forecast[index - 7] ?? null : null,
    }
  })
}
