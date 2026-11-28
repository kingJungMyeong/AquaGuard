import type {
  AgentStatus, ApiResponse, ChatAnswer, DatabaseArchive, DatabaseStatus, Environment, FarmAlert, FarmIdentity, FarmSummary,
  Forecast, RiskAssessment, SourceStatus, Species, SpeciesCatalog,
} from '../data/types'

const connectionError = '서버에 연결할 수 없습니다. FastAPI가 실행 중인지 확인한 뒤 다시 시도해 주세요.'

async function request<T>(path: string, signal: AbortSignal, body?: object): Promise<ApiResponse<T>> {
  const timeout = AbortSignal.timeout(path === "/chat" ? 105000 : 23000)
  let response: Response
  try {
    response = await fetch('/api' + path, {
      signal: AbortSignal.any([signal, timeout]), cache: 'no-store',
      ...(body && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new Error(timeout.aborted ? '서버 응답 시간이 초과되었습니다. 다시 시도해 주세요.' : connectionError)
  }

  if (!response.ok) {
    if (response.status === 404) throw new Error('요청한 양식장 정보를 찾을 수 없습니다.')
    if (response.status === 422) throw new Error('선택한 양식장·어종 또는 입력값을 확인해 주세요.')
    throw new Error(connectionError)
  }

  const json = await response.json().catch(() => null) as ApiResponse<T> | null
  if (!json?.meta || typeof json.meta.isDemo !== 'boolean' || !('data' in json)) {
    throw new Error('AquaGuard API의 응답을 확인할 수 없습니다. 서버 주소와 실행 상태를 확인해 주세요.')
  }
  return json
}

export async function fetchCatalog(signal: AbortSignal) {
  const [farms, species, alerts, sources] = await Promise.all([
    request<readonly FarmSummary[]>('/farms', signal),
    request<SpeciesCatalog>('/species', signal),
    request<readonly FarmAlert[]>('/alerts', signal),
    request<readonly SourceStatus[]>('/sources', signal),
  ])
  return { farms, species, alerts, sources }
}

export async function fetchFarm(id: string, species: Species, signal: AbortSignal) {
  const path = '/farms/' + encodeURIComponent(id)
  const [farm, environment, risk, forecast] = await Promise.all([
    request<FarmIdentity>(path, signal),
    request<Environment>(path + '/environment', signal),
    request<RiskAssessment>(path + '/risk?' + new URLSearchParams({ species }), signal),
    request<Forecast>(path + '/forecast', signal),
  ])
  return { farm, environment, risk, forecast }
}

export async function sendQuestion(farmId: string, species: Species, question: string, signal: AbortSignal, previousQuestions: string[]) {
  const { data } = await request<ChatAnswer>('/chat', signal, { farmId, species, question, previousQuestions })
  return data
}

export async function fetchAgentStatus(signal: AbortSignal): Promise<AgentStatus> {
  const response = await fetch('/api/agent/status', { signal, cache: 'no-store' })
  if (!response.ok) throw new Error(connectionError)
  return response.json()
}

export async function fetchDatabaseStatus(signal: AbortSignal) {
  return (await request<DatabaseStatus>('/database/status', signal)).data
}

export async function fetchDatabaseArchive(farmId: string, signal: AbortSignal) {
  return (await request<DatabaseArchive | null>('/farms/' + encodeURIComponent(farmId) + '/archive', signal)).data
}
