import type { RiskAssessment } from '../data/types'
import { riskLabels } from '../domain/monitoring'

const names: Record<string, string> = {
  high_temperature: '고수온', low_temperature: '저수온', rapid_temperature: '급격한 수온 변화',
  low_oxygen: '저산소', red_tide: '적조 특보', salinity: '염분 이상',
}

export default function RiskEvidence({ assessment }: { assessment: RiskAssessment }) {
  if (!assessment.evidence?.length) return null
  return <details className="risk-evidence">
    <summary>항목별 판단 근거{assessment.missingRequiredFields.length > 0
      && ` · 부분 분석 · 미확인 ${assessment.missingRequiredFields.length}개`}</summary>
    <ul>{assessment.evidence.map(item => <li key={item.kind}>
      <strong>{names[item.kind]} · {riskLabels[item.status]}</strong>
      <p>{item.detail}{item.value != null && item.status === 'unknown' ? ` · 관측 ${item.value} ${item.unit ?? ''}` : ''}
        {item.freshness === 'stale' && ' · 오래된 관측'}</p>
      {item.sourceUrl && <a href={item.sourceUrl} target="_blank" rel="noreferrer">{item.sourceTitle}</a>}
    </li>)}</ul>
    <ul>{[...(assessment.limitations ?? []), ...(assessment.checks ?? [])].map(note => <li key={note}>{note}</li>)}</ul>
  </details>
}
