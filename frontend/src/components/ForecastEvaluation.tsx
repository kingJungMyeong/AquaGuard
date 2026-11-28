import type { PredictionEvaluation } from '../data/types'

export const modelNames: Record<string, string> = {
  persistence: '최근값 유지', 'moving-average': '이동평균', 'linear-trend': '선형회귀 추세',
}

export default function ForecastEvaluation({ evaluation }: { evaluation: PredictionEvaluation | null | undefined }) {
  if (!evaluation) return <section className="card api-notice">검증할 관측소 수온 이력이 없습니다.</section>
  const { dataStart, dataEnd, samples, missingDays, scores, days, selected } = evaluation
  return <section className="card table-card forecast-evaluation">
    <div className="panel-heading"><div><h2>관측소별 예측 검증</h2>
      <p>{evaluation.stationName} ({evaluation.stationCode}) · {dataStart}~{dataEnd} · 일평균 {samples}건 · 결측 {missingDays}일</p>
      <p>선택 모델 · {selected ? modelNames[selected] : '판단 보류'}
        {evaluation.testStart && ` · 독립 검증 ${evaluation.testStart}~${evaluation.testEnd}`}</p>
    </div></div>
    {!!scores.length && <div className="table-scroll"><table>
      <thead><tr><th>예측 기간</th>{Object.values(modelNames).map(label => <th key={label}>{label} MAE / RMSE (°C)</th>)}<th>표본</th></tr></thead>
      <tbody>{Array.from({length: 7}, (_, i) => i + 1).map(h => <tr key={h}><th scope="row">{h}일</th>
        {Object.keys(modelNames).map(model => {
          const score = scores.find(s => s.horizon === h && s.model === model)
          return <td key={model}>{score ? `${score.mae.toFixed(2)} / ${score.rmse.toFixed(2)}` : '자료 부족'}</td>
        })}<td>{scores.find(s => s.horizon === h)?.samples ?? 0}</td>
      </tr>)}</tbody>
    </table></div>}
    {!!days.length && <ul className="evaluation-days">{days.map(day => <li key={day.day}>{day.day} · {day.value == null
      ? '판단 보류' : `${day.value.toFixed(2)}°C (참고 범위 ${day.lower?.toFixed(2)}~${day.upper?.toFixed(2)}°C)`}</li>)}</ul>}
    <ul className="evaluation-limitations">{evaluation.limitations.map(item => <li key={item}>{item}</li>)}</ul>
  </section>
}
