import { useEffect, useState } from 'react'
import { fetchDatabaseArchive, fetchDatabaseStatus } from '../api/client'
import type { DatabaseArchive, DatabaseStatus } from '../data/types'

const formatAt = (value: string) => new Date(value).toLocaleString('ko-KR', { timeZone: 'Asia/Seoul' })
const labels = {
  disabled: '데이터베이스 비활성',
  unavailable: '데이터베이스 연결 또는 스키마 확인 실패',
  degraded: '데이터베이스 일부 저장·조회 실패',
  connected: 'PostgreSQL 연결됨',
}

export default function DatabaseHistory({ farmId, refreshKey, isDemo }: {
  farmId?: string; refreshKey?: Date; isDemo: boolean
}) {
  const [status, setStatus] = useState<DatabaseStatus>()
  const [archive, setArchive] = useState<{ farmId: string; data: DatabaseArchive | null }>()
  const [statusError, setStatusError] = useState('')
  const [archiveError, setArchiveError] = useState<{ farmId: string; message: string }>()

  useEffect(() => {
    const controller = new AbortController()
    fetchDatabaseStatus(controller.signal).then(data => {
      setStatus(data)
      setStatusError('')
    }).catch(() => {
      if (!controller.signal.aborted) setStatusError('데이터베이스 연결 상태를 불러오지 못했습니다.')
    })
    return () => controller.abort()
  }, [refreshKey])

  useEffect(() => {
    if (isDemo || !farmId || !status?.counts) return
    const controller = new AbortController()
    fetchDatabaseArchive(farmId, controller.signal).then(data => {
      setArchive({ farmId, data })
      setArchiveError(undefined)
    }).catch(() => {
      if (!controller.signal.aborted) setArchiveError({ farmId, message: '저장 이력 요청에 실패했습니다.' })
    })
    return () => controller.abort()
  }, [farmId, isDemo, refreshKey, status])

  const data = archive?.farmId === farmId ? archive?.data : undefined
  const error = archiveError?.farmId === farmId ? archiveError?.message : undefined
  return <section className="card" aria-label="데이터베이스 저장 현황">
    <div className="panel-heading"><h2>데이터베이스 저장 현황</h2></div>
    <div style={{ padding: '0 1rem 1rem' }}>
      <p role="status">{statusError || (status ? labels[status.state] : '데이터베이스 상태 확인 중')}</p>
      {!statusError && status?.counts && <p>관측자료 {status.counts.marine_observations.toLocaleString()}건 · 일별 수온 {status.counts.temperature_history.toLocaleString()}건</p>}
      {!statusError && status?.errors.length ? <p>확인 필요 · {status.errors.join(', ')}</p> : null}
      {isDemo && <p>실제 이력은 LIVE 모드에서 확인할 수 있습니다.</p>}
      {!isDemo && !statusError && status?.counts && farmId && <>
        {error ? <p role="alert">{error}</p> : data === undefined ? <p>저장 이력 확인 중</p> : data === null
          ? <p>저장 이력을 조회할 수 없습니다.</p> : <>
          <details open><summary>과거 수온 관측 이력 ({data.observations.length}건)</summary>
            {data.observations.length ? <ul>{data.observations.map(item =>
              <li key={item.observedAt}>{formatAt(item.observedAt)} · {item.station.name} · {item.value.toFixed(2)} °C · {item.source}</li>)}</ul> : <p>저장된 수온 이력이 없습니다.</p>}
          </details>
          <details><summary>위험 알림 이력 ({data.alerts.length}건)</summary>
            {data.alerts.length ? <ul>{data.alerts.map(item =>
              <li key={item.id}>{formatAt(item.happenedAt)} · {item.title} · {item.detail}</li>)}</ul> : <p>저장된 알림이 없습니다.</p>}
          </details>
          <details><summary>수온 예측 이력 ({data.forecasts.length}건)</summary>
            {data.forecasts.length ? <ul>{data.forecasts.map(item =>
              <li key={item.generatedAt + item.evaluation.dataEnd}>{formatAt(item.generatedAt)} · {item.evaluation.stationName} · {item.evaluation.selected ?? '모델 선택 보류'}
                {item.evaluation.days.some(day => day.value !== null) ? <ul>{item.evaluation.days.map(day =>
                  <li key={day.day}>{day.day} · {day.value === null ? '예측 보류' : day.value.toFixed(2) + ' °C'}</li>)}</ul>
                  : <p>공개 가능한 예측값이 없어 보류했습니다.</p>}
              </li>)}</ul> : <p>저장된 예측 이력이 없습니다.</p>}
          </details>
        </>}
      </>}
    </div>
  </section>
}

