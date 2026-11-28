import { useId, useMemo } from 'react'
import { ChartNoAxesCombined } from 'lucide-react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Forecast } from '../data/types'
import { modelNames } from './ForecastEvaluation'
import { sourceName } from './LiveSources'
import { chartPoints } from '../domain/monitoring'

export default function TemperatureChart({ series, observedAt }: { series: Forecast; observedAt: string | null }) {
  const isDemo = series.method === 'demo-example'
  const hasPrediction = series.method !== 'observed-only'
  const end = series.windowEnd ?? observedAt
  const points = useMemo(() => end ? chartPoints(series, end) : [], [series, end])
  const gradientId = useId()
  const final = series.forecast.at(-1)
  return <section className="card chart-card" aria-label="수온 변화 추세">
    <div className="panel-heading chart-heading">
      <div className="panel-title"><ChartNoAxesCombined size={18} /><h2>수온 변화 추세</h2></div>
      <span className="tag">{hasPrediction ? '관측 7일 · 예측 최대 7일' : '최근 7일 관측'}</span>
    </div>
    <div className="chart-caption"><span>{isDemo ? '테스트 수온 및 예시 예측' : '관측소 일별 수온'}</span>
      <div className="chart-legend"><span><i />{isDemo ? '테스트 관측' : '실제 관측'}</span>{hasPrediction && <span><i />{isDemo ? '예시 예측' : '모델 예측'}</span>}</div>
    </div>
    {points.some(point => point.observed !== null || point.forecast !== null) ? <div className="chart-body">
      <ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{ width: 450, height: 215 }}>
        <ComposedChart data={points} margin={{ top: 17, left: -12, right: 16, bottom: 3 }}>
          <defs><linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#29a4eb" stopOpacity={0.24} />
            <stop offset="100%" stopColor="#29a4eb" stopOpacity={0.02} />
          </linearGradient></defs>
          <CartesianGrid vertical={false} stroke="#e6edf5" strokeDasharray="4 4" />
          <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: '#60728c', fontSize: 12 }} tickMargin={9} minTickGap={14} />
          <YAxis domain={['dataMin - 1', 'dataMax + 1']} axisLine={false} tickLine={false} tick={{ fill: '#60728c', fontSize: 12 }} tickFormatter={(value: number) => value.toFixed(0) + '°'} />
          <Tooltip labelFormatter={value => isDemo ? `${value} · 데모` : String(value)}
            formatter={value => `${Number(value).toFixed(1)}°C`}
            contentStyle={{ border: '1px solid #dbe5ef', borderRadius: 10 }} />
          {hasPrediction && <ReferenceLine x={points[6].date} stroke="#b9cbe0" strokeDasharray="4 4" />}
          <Area type="monotone" name={isDemo ? '테스트 관측' : '실제 관측'} dataKey="observed" stroke="#1786d2" strokeWidth={2.6}
            fill={`url(#${gradientId})`} dot={{ r: 2.6, fill: '#fff', strokeWidth: 2 }} isAnimationActive={false} />
          {hasPrediction && <Line type="monotone" name={isDemo ? '예시 예측' : '모델 예측'} dataKey="forecast" stroke="#207bce" strokeWidth={2.4}
            strokeDasharray="6 5" dot={{ r: 2.5, fill: '#fff', strokeWidth: 1.5 }} isAnimationActive={false} />}
        </ComposedChart>
      </ResponsiveContainer>
    </div> : <p className="empty-note">{isDemo ? '표시할 테스트 수온이 없습니다.' : '표시할 인근 관측소의 최근 수온 이력이 없습니다.'}</p>}
    <div className="chart-footer"><span>{isDemo ? '가상 시나리오 · 모델 미적용' : series.evaluation?.selected && hasPrediction ? modelNames[series.evaluation.selected] + ' · 기간별 오차는 데이터 분석에서 확인' : '예측 보류 · 데이터 분석에서 사유 확인'}</span>{final != null && <span>{isDemo ? "7일 후 예시" : "7일 후 예측"} <strong>{final.toFixed(1)}°C</strong></span>}</div>
    {!isDemo && !!series.history?.length && <p className="live-provenance">
      {sourceName(series.history[0].source)} · {series.history[0].station.name} ({series.history[0].distanceKm} km) · 최신 관측일 {series.history.at(-1)?.observedAt.slice(0, 10)}
    </p>}
  </section>
}
