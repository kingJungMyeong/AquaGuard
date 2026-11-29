export type Species = '우럭' | '광어' | '참돔' | '굴'
export type Risk = 'normal' | 'caution' | 'danger' | 'unknown'
export type DatabaseStatus = {
  state: 'disabled' | 'unavailable' | 'degraded' | 'connected'
  counts: Record<string, number> | null
  errors: string[]
}

export type DatabaseArchive = {
  observations: NonNullable<Forecast['history']>
  alerts: FarmAlert[]
  forecasts: { generatedAt: string; evaluation: NonNullable<Forecast['evaluation']> }[]
}


export interface FarmIdentity {
  id: string
  name: string
  city: string
  location: string
  coordinates: [number, number]
  species: Species
}

export interface Environment {
  temperature: number | null
  oxygen: number | null
  salinity: number | null
  redTide: '미발생' | '예비주의' | '발생' | null
  tide: number | null
  readings?: Record<string, Reading> | null
  surveys?: Record<string, Reading> | null
  notices?: readonly RedTideNotice[] | null
}

export interface Forecast {
  observed: readonly (number | null)[]
  forecast: readonly (number | null)[]
  method: 'demo-example' | 'observed-only' | 'validated-model'
  windowEnd?: string | null
  history?: readonly Reading[]
  evaluation?: PredictionEvaluation | null
}

export interface FarmSummary extends FarmIdentity, Environment {
  risk: Risk
}

export interface FarmAlert {
  id: string
  farmId: string
  title: string
  detail: string
  happenedAt: string
  severity: 'caution' | 'danger'
  kind: 'temperature' | 'oxygen' | 'redTide'
}

export interface DataMetadata {
  source: 'aquaguard-demo' | 'public-marine'
  isDemo: boolean
  observedAt: string | null
  referenceAt: string
  freshness: 'current' | 'stale' | 'unknown'
  dataStatus: 'complete' | 'partial' | 'missing'
  missingFields: readonly string[]
}

export interface ApiResponse<T> {
  meta: DataMetadata
  data: T
}

export interface RiskAssessment {
  species: Species
  risk: Risk
  reasons: readonly string[]
  factors: readonly { metric: string; severity: 'caution' | 'danger'; reason: string }[]
  missingRequiredFields: readonly string[]
  evidence?: readonly {
    kind: string; status: Risk; detail: string; value: number | null; unit: string | null
    threshold: number | null; freshness: string; sourceTitle: string | null; sourceUrl: string | null
  }[]
  limitations?: readonly string[]
  checks?: readonly string[]
}

export interface SpeciesCatalog {
  note: string
  rules: readonly {
    species: Species
    temperatureCaution: number
    temperatureDanger: number
    oxygenCaution: number
    oxygenDanger: number
  }[]
}

export interface ChatToolCall {
  name: string
  farmIds: readonly string[]
  outcome: 'ok' | 'not-found' | 'error'
}

export interface ChatAnswer {
  farmId: string
  species: Species
  answer: string
  model: string | null
  sources: readonly { title: string; url: string }[]
  toolCalls: readonly ChatToolCall[]
  fallbackReason: string | null
  elapsedMs: number | null
  mode: 'demo-rules' | 'live-summary-unverified' | 'ollama-tools' | 'rules-fallback'
  execution?: {
    framework: 'LangGraph'
    integration: 'LangChain'
    model: string | null
    steps: readonly string[]
    rounds: number
    limitations: readonly string[]
    fallbackToolCalls: readonly ChatToolCall[]
  } | null
}

export interface Reading {
  value: number
  unit: string
  source: string
  observedAt: string
  collectedAt: string
  station: { code: string; name: string; latitude: number; longitude: number; catalog: string }
  distanceKm: number
  depthM: number | null
  storedFallback?: boolean
  freshness: 'current' | 'stale' | 'historical'
  precision: 'instant' | 'day'
}

interface RedTideNotice {
  code: string
  reportDate: string
  areas: readonly string[]
  bulletin: string | null
  densities?: readonly number[]
}

export interface SourceStatus {
  id: string
  name: string
  keyConfigured: boolean
  callSucceeded: boolean | null
  dataReceived: boolean
  fields: readonly string[]
  latestObservedAt: string | null
  latestDate: string | null
  httpStatuses: readonly number[]
  resultCodes: readonly string[]
  status: string
  message: string
}


export interface PredictionEvaluation {
  stationCode: string
  stationName: string
  dataStart: string
  dataEnd: string
  samples: number
  missingDays: number
  selected: string | null
  testStart: string | null
  testEnd: string | null
  scores: readonly { model: string; horizon: number; mae: number; rmse: number; samples: number }[]
  days: readonly { day: string; horizon: number; value: number | null; lower: number | null; upper: number | null }[]
  limitations: readonly string[]
}

export interface ChatTurn { question: string; answer: ChatAnswer }

export interface AgentStatus {
  enabled: boolean; connected: boolean; installed: boolean
  model: string | null; context: number | null; state: string
}
