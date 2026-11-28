import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Bot, Info, RotateCcw, Send, Sparkles } from 'lucide-react'
import type { AgentStatus, ChatTurn, FarmIdentity, Species } from '../data/types'
import { fetchAgentStatus, sendQuestion } from '../api/client'

const questions = ['현재 위험 단계는?', '용존산소는 어떤가요?', '향후 수온 추세는?', '현재 적조가 발생했나요?']
const statusLabels: Record<string, string> = {
  ready: 'Ollama 연결됨', disabled: '규칙 상담', unavailable: 'Ollama 연결 끊김',
  configuration: 'Ollama 설정 확인', 'missing-model': '모델 설치 확인',
}

function inline(line: string): ReactNode {
  return line.split(/(\*\*[^*]+\*\*)/g).map((part, index) => part.startsWith('**')
    ? <strong key={index}>{part.slice(2, -2)}</strong> : part)
}

function AnswerMarkdown({ content }: { content: string }) {
  return <>{content.split(/\n{2,}/).map((block, i) => {
    const lines = block.split('\n')
    const heading = lines[0].startsWith('### ') ? lines.shift()?.slice(4) : undefined
    const bullets = lines.length > 0 && lines.every(line => line.startsWith('- '))
    return <div className="chat-answer-block" key={i}>
      {heading && <h3>{heading}</h3>}
      {bullets ? <ul>{lines.map((line, j) => <li key={j}>{inline(line.slice(2))}</li>)}</ul>
        : lines.map((line, j) => <p key={j}>{inline(line)}</p>)}
    </div>
  })}</>
}

export default function Consultation({ farm, species, isDemo, turns, onTurns }: {
  farm: FarmIdentity; species: Species; isDemo: boolean; turns: readonly ChatTurn[]; onTurns: (next: ChatTurn[]) => void
}) {
  const [input, setInput] = useState('')
  const [agent, setAgent] = useState<AgentStatus>()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string>()
  const request = useRef<AbortController | null>(null)
  const stream = useRef<HTMLDivElement>(null)
  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => {
    if (isDemo) return
    const controller = new AbortController()
    fetchAgentStatus(controller.signal).then(setAgent).catch(() => {
      if (!controller.signal.aborted) setAgent({ enabled: false, connected: false, installed: false, model: null, context: null, state: 'unavailable' })
    })
    return () => controller.abort()
  }, [isDemo])
  useEffect(() => {
    if (stream.current) stream.current.scrollTop = stream.current.scrollHeight
  }, [turns, pending])

  async function ask(question: string) {
    const trimmed = question.trim()
    if (!trimmed || request.current) return
    const controller = new AbortController()
    request.current = controller
    setPending(true)
    setError(undefined)
    try {
      const answer = await sendQuestion(farm.id, species, trimmed, controller.signal, turns.slice(-3).map(turn => turn.question))
      if (!controller.signal.aborted) {
        onTurns([...turns, { question: trimmed, answer }])
        setInput('')
      }
    } catch (error) {
      if (!controller.signal.aborted) setError(error instanceof Error ? error.message : '상담 요청에 실패했습니다.')
    } finally {
      request.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void ask(input)
  }

  return <section className="card consult-card" aria-label="AI 양식장 상담">
    <div className="consult-heading">
      <span className="consult-icon"><Bot size={23} /></span>
      <div><h2>AI 양식장 상담</h2><p>{isDemo ? '테스트 데이터' : agent?.model ?? '로컬 모델 확인 중'}</p></div>
      <span className="tag consult-tag">{isDemo ? '데모' : agent ? statusLabels[agent.state] : '확인 중'}</span>
    </div>
    <div className="consult-context"><span className="context-dot" />{farm.name}<span className="context-species">{species}</span>
      <button type="button" className="text-button" aria-label="대화 초기화" disabled={pending || !turns.length}
        onClick={() => { onTurns([]); setError(undefined); setInput('') }}><RotateCcw size={15} /></button>
    </div>
    <div className="chat-stream" ref={stream} role="log" aria-label="상담 메시지">
      <div className="message-row"><span className="message-icon"><Bot size={16} /></span>
        <div className="message"><strong>안녕하세요!</strong><p>{farm.name}의 위험도, 해양환경, 수온 추세를 질문해 보세요.</p></div>
      </div>
      {turns.map(({ question, answer }, index) => <div className="chat-turn" key={index}>
        <div className="message message-user">{question}</div>
        <div className="message-row"><span className="message-icon"><Bot size={16} /></span><div className="message chat-answer">
          <p className="meta">{answer.mode === 'ollama-tools' ? 'Ollama · ' + answer.model
            : answer.mode === 'demo-rules' ? '데모 규칙 응답' : '규칙 기반 응답'}
          {answer.elapsedMs != null && ` · ${(answer.elapsedMs / 1000).toFixed(1)}초`}</p>
          {answer.fallbackReason && <p className="chat-error">{answer.fallbackReason} 규칙 기반 자료를 표시합니다.</p>}
          <AnswerMarkdown content={answer.answer} />
          {!!answer.sources.length && <details><summary>답변 출처 ({answer.sources.length})</summary>
            <ul>{answer.sources.map(source => <li key={source.title + source.url}>
              <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></li>)}</ul>
          </details>}
          {!!answer.toolCalls.length && <details><summary>실제 도구 호출 ({answer.toolCalls.length})</summary>
            <ul>{answer.toolCalls.map((call, i) => <li key={i}>{call.name}
              {call.farmIds.length ? ` · ${call.farmIds.join(', ')}` : ''}{call.outcome !== 'ok' && ' · 양식장 없음'}</li>)}</ul>
          </details>}
        </div></div>
      </div>)}
      {pending && <p className="meta" role="status">도구를 조회하고 답변을 생성하는 중입니다.</p>}
    </div>
    <div className="chat-controls">
      {error && <p className="chat-error" role="alert">{error}</p>}
      <p className="prompt-label"><Sparkles size={15} /> 추천 질문</p>
      <div className="prompts">{questions.map(question => <button type="button" key={question} disabled={pending} onClick={() => void ask(question)}>{question}</button>)}</div>
      <form className="chat-form" onSubmit={submit}>
        <input aria-label="상담 질문" value={input} onChange={event => setInput(event.target.value)} placeholder="궁금한 점을 입력해 주세요" maxLength={300} disabled={pending} />
        <button className="send-button" type="submit" aria-label="질문 전송" disabled={pending || !input.trim()}><Send size={17} /></button>
      </form>
      <p className="chat-disclaimer"><Info size={14} /> {isDemo ? '테스트용 규칙 기반 응답입니다.' : '인근 관측소 및 공식 지침 기반 상담'}</p>
    </div>
  </section>
}
