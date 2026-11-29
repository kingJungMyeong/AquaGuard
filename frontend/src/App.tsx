import type { ChatTurn } from './data/types'
import { useEffect, useRef, useState } from 'react'
import {
  Activity, Bell, CalendarDays, ChartColumnIncreasing, ChartNoAxesCombined, ChevronDown, ChevronRight,
  CircleAlert, Droplet, Fish, FlaskConical, LayoutDashboard, MapPin, MessageSquare, RefreshCw,
  ShieldAlert, Thermometer, Waves, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import FarmMap from './components/FarmMap'
import TemperatureChart from './components/TemperatureChart'
import ForecastEvaluation from './components/ForecastEvaluation'
import DatabaseHistory from './components/DatabaseHistory'
import RiskEvidence from './components/RiskEvidence'
import Consultation from './components/Consultation'
import { LiveProvenance, SourcePanel } from './components/LiveSources'
import { useMonitoring } from './api/useMonitoring'
import type { DataMetadata, Environment as EnvironmentReadings, FarmAlert, FarmIdentity, FarmSummary, Risk, RiskAssessment, Species } from './data/types'
import { formatDateTime, riskLabels } from './domain/monitoring'

const pages = {
  dashboard: { label: '대시보드', icon: LayoutDashboard, title: '통합 모니터링 대시보드', description: '양식장별 해양환경과 위험 현황을 확인하세요.' },
  farms: { label: '양식장 관리', icon: Fish, title: '양식장 관리', description: '등록된 데모 양식장을 선택하고 위치와 어종을 확인하세요.' },
  forecast: { label: '위험 예측', icon: ChartNoAxesCombined, title: '위험 예측', description: '선택한 양식장의 위험 근거와 수온 추세를 확인하세요.' },
  chat: { label: 'AI 상담', icon: MessageSquare, title: 'AI 양식장 상담', description: '해양환경, 위험도, 수온 전망과 대응 지침을 질문해 보세요.' },
  analysis: { label: '데이터 분석', icon: ChartColumnIncreasing, title: '데이터 분석', description: '양식장 관측지표와 선택한 관측소의 모델 검증 결과를 확인하세요.' },
}

type Page = keyof typeof pages
const pageIds = Object.keys(pages) as Page[]

function currentPage(): Page {
  const hash = window.location.hash.slice(1)
  return pageIds.find(page => page === hash) ?? 'dashboard'
}

function Status({ risk }: { risk: Risk }) {
  return <span className={`status-badge ${risk}`}><i />{riskLabels[risk]}</span>
}

function FarmDetails({ farm, species, speciesOptions, assessment, error, onSpecies }: {
  farm: FarmIdentity; species: Species; speciesOptions: readonly Species[]
  assessment?: RiskAssessment; error?: string; onSpecies: (species: Species) => void
}) {
  const { risk, reasons } = assessment ?? { risk: 'unknown', reasons: [] }
  return <section className="card detail-card" aria-label="선택한 양식장 상세">
    <div className="detail-head">
      <span className="section-icon"><Fish size={21} /></span>
      <div><h2>{farm.name}</h2><p><MapPin size={14} />{farm.location}</p></div>
      <label className="species-control"><span>양식 어종</span><span className="select-wrap">
        <select value={species} onChange={event => onSpecies(event.target.value as Species)}>
          {speciesOptions.map(item => <option key={item}>{item}</option>)}
        </select><ChevronDown size={14} />
      </span></label>
    </div>
    <div className={`risk-callout ${risk}`} aria-live="polite">
      <ShieldAlert size={20} className="risk-symbol" />
      <div><div className="risk-title"><strong>현재 위험도</strong> {assessment && <Status risk={risk} />}</div>
        {assessment ? <ul>{reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
          : <p role={error ? undefined : 'status'}>{error ? '위험도를 불러오지 못했습니다.' : '서버에서 위험도를 조회하는 중입니다.'}</p>}
      </div>
    </div>
    {assessment && <RiskEvidence assessment={assessment} />}
  </section>
}

function Environment({ farm, meta }: { farm: EnvironmentReadings; meta: DataMetadata }) {
  const { observedAt, freshness } = meta
  const metrics: { label: string; value: string; unit?: string; icon: LucideIcon; tone: string }[] = [
    { label: '수온', value: farm.temperature?.toFixed(1) ?? '—', unit: '°C', icon: Thermometer, tone: 'coral' },
    { label: '용존산소', value: farm.oxygen?.toFixed(1) ?? '—', unit: 'mg/L', icon: Droplet, tone: 'blue' },
    { label: '염분', value: farm.salinity?.toFixed(1) ?? '—', unit: 'psu', icon: Waves, tone: 'teal' },
    { label: '적조', value: farm.redTide ?? '—', icon: Activity, tone: 'violet' },
    { label: '조위', value: farm.tide?.toFixed(2) ?? '—', unit: 'm', icon: Waves, tone: 'blue' },
  ]
  return <section className="card environment-card" aria-label="주요 해양환경 정보">
    <div className="panel-heading">
      <div className="panel-title"><Activity size={18} /><h2>주요 해양환경 정보</h2></div>
      <span className="meta environment-time">
        {observedAt ? <time dateTime={observedAt}>{formatDateTime(observedAt)} KST</time> : '관측 시각 없음'}
        {freshness === 'stale' && ' · 오래된 자료'}
      </span>
    </div>
    <div className="metric-grid">{metrics.map(({ icon: Icon, label, value, unit, tone }) =>
      <div className="metric" key={label}>
        <span className={`metric-icon ${tone}`}><Icon size={17} /></span>
        <span className="metric-label">{label}</span>
        <span className={`metric-value ${unit ? '' : 'metric-text'}`}>{value === '—' ? <span className="missing">{label === '적조' && !meta.isDemo ? '확인 불가' : '자료 없음'}</span> : <>{value}{unit && <small> {unit}</small>}</>}</span>
      </div>)}</div>
    {!meta.isDemo && <LiveProvenance farm={farm} />}
  </section>
}

const alertIcons = { temperature: Thermometer, oxygen: Droplet, redTide: Waves }

function AlertList({ alerts, onSelect }: { alerts: readonly FarmAlert[]; onSelect: (id: string) => void }) {
  if (!alerts.length) return <p className="empty-note">표시할 위험 알림이 없습니다.</p>
  return <ul className="alert-list">{alerts.map(alert => {
    const Icon = alertIcons[alert.kind]
    return <li key={alert.id}>
      <button className="alert-row" type="button" onClick={() => onSelect(alert.farmId)}>
        <span className={`alert-icon ${alert.severity}`}><Icon size={17} /></span>
        <span className="alert-copy"><span className="alert-title">{alert.title}</span><span className="alert-detail">{alert.detail}</span></span>
        <span className="alert-meta"><Status risk={alert.severity} /><time dateTime={alert.happenedAt}>{formatDateTime(alert.happenedAt)}</time></span>
      </button>
    </li>
  })}</ul>
}

function FarmTable({ farms, selected, species, assessment, onSelect, analysis = false }: {
  farms: readonly FarmSummary[]; selected: FarmIdentity; species: Species; assessment?: RiskAssessment
  onSelect: (id: string) => void; analysis?: boolean
}) {
  const metric = (value: number | null) => value === null ? '자료 없음' : value.toFixed(1)
  return <section className="card table-card">
    <div className="panel-heading"><div className="panel-title"><Fish size={19} /><h2>{analysis ? '양식장별 해양환경 관측값' : '등록 양식장'}</h2></div><span className="tag">{farms.length}곳</span></div>
    <div className="table-scroll"><table><thead><tr><th>양식장</th><th>어종</th><th>위험도</th>
      {analysis ? <><th>수온 (°C)</th><th>용존산소 (mg/L)</th><th>염분 (psu)</th><th>적조</th><th>조위 (m)</th></> : <th>위치</th>}
    </tr></thead><tbody>{farms.map(farm => {
      const active = farm.id === selected.id
      const farmSpecies = active ? species : farm.species
      const risk = active ? assessment?.risk ?? (farmSpecies === farm.species ? farm.risk : undefined) : farm.risk
      return <tr key={farm.id} className={active ? 'active-row' : ''}>
        <th scope="row"><button type="button" className="text-button" aria-pressed={active} onClick={() => onSelect(farm.id)}>{farm.name}</button></th>
        <td>{farmSpecies}</td><td>{risk ? <Status risk={risk} /> : '조회 중'}</td>
        {analysis ? <><td>{metric(farm.temperature)}</td><td>{metric(farm.oxygen)}</td><td>{metric(farm.salinity)}</td><td>{farm.redTide ?? '자료 없음'}</td><td>{farm.tide?.toFixed(2) ?? '자료 없음'}</td></> : <td>{farm.location}</td>}
      </tr>
    })}</tbody></table></div>
  </section>
}

export default function App() {
  const {
    catalog, activeFarm: farm, activeSpecies: species, details: detailResult,
    loadingCatalog, catalogError, lastReload, selectFarm, selectSpecies, refresh,
  } = useMonitoring()
  const [chatThreads, setChatThreads] = useState<Record<string, ChatTurn[]>>({})
  const [page, setPage] = useState(currentPage)
  const [alertFarmId, setAlertFarmId] = useState('')
  const alertDialog = useRef<HTMLDialogElement>(null)
  const detail = detailResult && 'data' in detailResult ? detailResult.data : undefined
  const detailError = detailResult && 'error' in detailResult ? detailResult.error : undefined
  const sampleAt = detail ? detail.environment.meta.observedAt : catalog?.farms.meta.observedAt
  const farmList = catalog?.farms.data ?? []
  const alerts = catalog?.alerts.data ?? []
  const connected = Boolean(catalog)
  const isDemo = catalog?.farms.meta.isDemo

  useEffect(() => {
    const updatePage = () => setPage(currentPage())
    window.addEventListener('hashchange', updatePage)
    return () => window.removeEventListener('hashchange', updatePage)
  }, [])

  useEffect(() => {
    if (!connected) alertDialog.current?.close()
  }, [connected])

  function selectAlert(id: string) {
    selectFarm(id)
    alertDialog.current?.close()
    if (page !== 'dashboard') window.location.hash = 'dashboard'
  }

  const details = farm && species && catalog && <FarmDetails farm={detail?.farm.data ?? farm} species={species}
    speciesOptions={catalog.species.data.rules.map(rule => rule.species)} assessment={detail?.risk.data}
    onSpecies={selectSpecies} error={detailError} />
  const detailPlaceholder = <div className="card api-notice" role={detailError ? undefined : 'status'}>
    {detailError ? '관측·예측 정보를 불러오지 못했습니다.' : '서버에서 관측·예측 정보를 불러오는 중입니다.'}
  </div>
  const chart = detail
    ? <TemperatureChart series={detail.forecast.data} observedAt={detail.forecast.meta.observedAt} />
    : detailPlaceholder
  const chatKey = farm && species ? farm.id + ':' + species : ''
  const chat = farm && species && <Consultation key={chatKey} farm={farm} species={species}
    isDemo={isDemo !== false} turns={chatThreads[chatKey] ?? []}
    onTurns={turns => setChatThreads(previous => ({ ...previous, [chatKey]: turns }))} />

  return <>
    <header className="site-header">
      <div className="header-inner">
        <a className="brand" href="#dashboard" aria-label="AquaGuard 대시보드"><span className="brand-mark"><Waves size={23} strokeWidth={2.3} /></span><span>Aqua<span>Guard</span></span></a>
        <nav className="main-nav" aria-label="주 메뉴">{pageIds.map(id => {
          const { icon: Icon, label } = pages[id]
          return <a key={id} href={`#${id}`} aria-current={page === id ? 'page' : undefined}><Icon size={17} />{label}</a>
        })}</nav>
        <button className="header-bell icon-button" type="button" aria-label="알림 목록 열기" disabled={!connected} onClick={() => alertDialog.current?.showModal()}><Bell size={20} /><i /></button>
      </div>
    </header>

    <main className="workspace mx-auto w-full">
      <div className="page-heading">
        <div>
          {isDemo === true
            ? <span className="demo-banner"><FlaskConical size={14} /> DEMO - 테스트 데이터 사용 중</span>
            : isDemo === false && <span className="demo-banner live-banner"><Activity size={14} /> LIVE - 공공데이터 모드</span>}
          <h1>{pages[page].title}</h1>
          <p>{pages[page].description}</p>
        </div>
        <div className="page-actions">
          {farm && <label className="farm-select select-wrap"><MapPin size={17} /><select aria-label="양식장 선택" value={farm.id} onChange={event => selectFarm(event.target.value)}>
            {farmList.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select><ChevronDown size={15} /></label>}
          {sampleAt && <span className="sample-clock"><CalendarDays size={16} /><time dateTime={sampleAt}>{isDemo ? '샘플' : '최근 관측'} {formatDateTime(sampleAt)} KST</time></span>}
          <button className="refresh-button icon-button" type="button" title="데이터 새로고침" aria-label="데이터 새로고침" onClick={refresh} disabled={loadingCatalog}><RefreshCw size={19} /></button>
          {lastReload && <p className="reload-status" role="status">서버 데이터 다시 불러옴 · {new Intl.DateTimeFormat('ko-KR', {
            timeZone: 'Asia/Seoul', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
          }).format(lastReload)} KST</p>}
        </div>
      </div>

      {loadingCatalog && <p className="card api-notice" role="status">FastAPI에서 데이터를 불러오는 중입니다.</p>}
      {catalog && isDemo === false && <SourcePanel sources={catalog.sources.data} />}
      {catalogError && <div className="card api-notice api-error" role="alert">
        <strong>데이터를 불러오지 못했습니다.</strong><p>{catalogError}</p>
        <button className="text-button" type="button" onClick={refresh}>다시 시도</button>
      </div>}
      {connected && !farm && <p className="card api-notice" role="status">표시할 양식장이 없습니다.</p>}
      {detailError && <div className="api-retry"><p role="alert">{detailError}</p><button className="text-button" type="button" onClick={refresh}>양식장 데이터 다시 시도</button></div>}

      {farm && species && <>
        {page === 'dashboard' && <div className="dashboard">
          <div className="dashboard-column dashboard-left">
            <section className="card map-card" aria-label="양식장 위치 지도">
              <div className="panel-heading"><div className="panel-title"><MapPin size={18} /><h2>양식장 위치</h2></div><span className="tag">{farmList.length}개 양식장</span></div>
              <FarmMap farms={farmList} selected={farm} species={species} assessment={detail?.risk.data} onSelect={selectFarm} />
              <div className="map-legend">{(['normal', 'caution', 'danger', 'unknown'] as const).map(risk => <span key={risk}><i className={risk} />{riskLabels[risk]}</span>)}</div>
            </section>
            <section className="card recent-card" aria-label="최근 위험 알림">
              <div className="panel-heading"><div className="panel-title"><Bell size={18} /><h2>최근 위험 알림</h2></div>
                <button type="button" className="text-button more-alerts" onClick={() => alertDialog.current?.showModal()}>전체 보기 <ChevronRight size={15} /></button>
              </div>
              <AlertList alerts={alerts.slice(0, 3)} onSelect={selectAlert} />
            </section>
          </div>
          <div className="dashboard-column dashboard-center">
            {details}
            {detail && <Environment farm={detail.environment.data} meta={detail.environment.meta} />}
            {chart}
          </div>
          <div className="dashboard-column dashboard-right">{chat}</div>
        </div>}

        {page === 'farms' && <div className="secondary-grid">
          <FarmTable farms={farmList} selected={farm} species={species} assessment={detail?.risk.data} onSelect={selectFarm} />
          <div className="dashboard-column">
            {details}
            <section className="card map-card" aria-label="선택 양식장과 인근 관측소">
              <div className="panel-heading"><h2>양식장 위치와 인근 관측소</h2></div>
              <FarmMap farms={farmList} selected={farm} species={species} assessment={detail?.risk.data} onSelect={selectFarm} />
              {isDemo === false && detail && <LiveProvenance farm={detail.environment.data} />}
            </section>
          </div>
        </div>}
        {page === 'forecast' && <div className="dashboard-column">
          <div className="secondary-grid">{chart}{details}</div>
          {isDemo === false && detail && <ForecastEvaluation evaluation={detail.forecast.data.evaluation} />}
        </div>}
        {page === 'chat' && <div className="secondary-chat">{chat}</div>}
        {page === 'analysis' && <div className="dashboard-column">
          <FarmTable farms={farmList} selected={farm} species={species} assessment={detail?.risk.data} onSelect={selectFarm} analysis />
          {isDemo === false && <ForecastEvaluation evaluation={detail?.forecast.data.evaluation} />}
          <DatabaseHistory farmId={farm?.id} refreshKey={lastReload} isDemo={isDemo !== false} />
        </div>}
      </>}

      <footer className="site-footer"><CircleAlert size={15} /> {isDemo === true ? '모든 관측값·위험 기준·예측은 데모 시나리오입니다.' : isDemo === false ? '인근 관측소 자료 기반 참고 판정입니다. 예측 오차와 미확인 항목을 확인해 주세요.' : 'AquaGuard 해양환경 모니터링'}</footer>
    </main>

    <dialog ref={alertDialog} className="alert-dialog" aria-labelledby="alerts-title" onClick={event => {
      if (event.target === event.currentTarget) alertDialog.current?.close()
    }}>
      <div className="card dialog-content">
        <div className="panel-heading"><div className="panel-title"><Bell size={19} /><h2 id="alerts-title">위험 알림</h2></div>
          <button className="icon-button" type="button" aria-label="알림 닫기" onClick={() => alertDialog.current?.close()}><X size={20} /></button>
        </div>
        <p className="meta dialog-note">{isDemo ? '테스트 알림' : '웹 내부 위험 알림'} · 한국 시각</p>
        <label className="dialog-note">
          양식장별 알림{' '}
          <select aria-label="알림 양식장 필터" value={alertFarmId} onChange={event => setAlertFarmId(event.target.value)}>
            <option value="">전체 양식장</option>
            {farmList.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select>
        </label>
        <AlertList alerts={alerts.filter(alert => !alertFarmId || alert.farmId === alertFarmId)} onSelect={selectAlert} />
      </div>
    </dialog>
  </>
}
