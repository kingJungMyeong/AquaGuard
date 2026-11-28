import type { Environment, SourceStatus } from '../data/types'
import { formatDateTime } from '../domain/monitoring'

const labels: Record<string, string> = { temperature: '수온', oxygen: '용존산소', salinity: '염분', tide: '조위' }

export function sourceName(source: string) {
  if (source === 'khoa') return '국립해양조사원'
  if (source === 'mof') return '해양수산부'
  return '국립수산과학원'
}

export function LiveProvenance({ farm }: { farm: Environment }) {
  const readings = Object.entries(farm.readings ?? {})
  const surveys = Object.entries(farm.surveys ?? {})
  return <div className="live-provenance">
    <p>시연 위치 인근 관측소의 자료입니다. 양식장 내부 센서 측정값은 제공되지 않습니다.</p>
    {!!readings.length && <details open>
      <summary>지표별 관측소와 출처</summary>
      <ul>{readings.map(([field, reading]) => <li key={field}>
        <strong>{labels[field]}</strong> · {reading.station.name} ({reading.station.code}, {reading.distanceKm} km) · {sourceName(reading.source)}
        {' · '}{formatDateTime(reading.observedAt)} KST{reading.freshness === 'stale' && ' · 오래된 자료'}
        {reading.storedFallback && ' · API 실패 시 저장 자료'}
        {" · 수집 "}{formatDateTime(reading.collectedAt)} KST
        {reading.depthM != null && ` · 수심 ${reading.depthM} m`}
      </li>)}</ul>
    </details>}
    <details>
      <summary>적조 조사·특보 및 어장환경 정기조사</summary>
      <p>적조 속보의 양식장 적용 해역은 확인 전입니다.</p>
      {(farm.notices ?? []).map(notice => <article key={notice.code}>
        <strong>{notice.reportDate} · 국립수산과학원</strong>
        {!!notice.areas.length && <p>{notice.areas.join(' · ')}</p>}
        {notice.bulletin && <p>{notice.bulletin}</p>}
        {!!notice.densities?.length && <p>원자료 생물밀도 범위 · {notice.densities[0]}~{notice.densities.at(-1)}</p>}
      </article>)}
      {!farm.notices?.length && <p>표시할 적조 자료가 없습니다.</p>}
      {!!surveys.length && <ul>{surveys.map(([field, reading]) => <li key={field}>
        정기조사 · {labels[field]} {reading.value} {reading.unit} · {reading.station.name} ({reading.station.code}, {reading.distanceKm} km)
        {' · '}{reading.precision === 'day' ? reading.observedAt.slice(0, 10) : formatDateTime(reading.observedAt)}
        {' · '}{sourceName(reading.source)}
      </li>)}</ul>}
    </details>
  </div>
}

export function SourcePanel({ sources }: { sources: readonly SourceStatus[] }) {
  return <details className="card source-panel">
    <summary>공공데이터 API 연결 상태 · 호출 성공 {sources.filter(source => source.callSucceeded).length}/{sources.length}</summary>
    <ul>{sources.map(source => <li key={source.id}>
      <strong>{source.name}</strong> · 키 {source.keyConfigured ? '설정됨' : '미설정'}
      {' · '}{source.callSucceeded === null ? '미호출' : source.callSucceeded ? '호출 성공' : '호출 실패'}
      {' · '}{source.dataReceived ? '자료 수신' : '수신 자료 없음'}
      <p>{source.message}</p>
      {!!source.httpStatuses.length && <p>HTTP {source.httpStatuses.join(", ")} · 결과 코드 {source.resultCodes.join(", ") || "없음"}</p>}
      {!!source.fields.length && <p>수신 항목 · {source.fields.join(', ')}</p>}
      {(source.latestObservedAt || source.latestDate) && <p>최신 · {source.latestObservedAt ? formatDateTime(source.latestObservedAt) + ' KST' : source.latestDate}</p>}
    </li>)}</ul>
  </details>
}
