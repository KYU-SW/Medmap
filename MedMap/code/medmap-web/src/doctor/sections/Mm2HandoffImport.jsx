import { useState } from 'react'
import * as defaultIntegrationApi from '../../api/integrationClient.js'
import { Mm2OpenError, openMm2 } from '../mm2/mm2Crypto.js'
import { MM2_COPY } from '../mm2/mm2Status.js'

const digitsOf = (value) => value.replace(/\D/g, '').slice(0, 12)

// 의사 PC: 환자 앱 구조화 인계(MM2/MM2F)를 연다.
//   1) 브라우저 안에서 복호화(번호는 여기서만 쓰고 바로 지움) → 2) 기존 통합 API 가 개수·내용 확인값·필수값을 다시 검사하고
//   제품 세션으로 변환 → 3) 세션은 기존 가져오기 경로(onImported → importSession)로 열어 가설 입력 전 잠금 규칙을 그대로 쓴다.
// seen: 이 화면에서 이미 연 인계(handoffId·contentDigest) — 같은 자료는 다시 열지 않고 알린다(팀 의사 화면과 같은 규칙).
export default function Mm2HandoffImport({ onImported, seen, api = defaultIntegrationApi, opener = openMm2, pending = false }) {
  const [text, setText] = useState('')
  const [digits, setDigits] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)
  const [blocked, setBlocked] = useState(null)

  async function submit(event) {
    event.preventDefault()
    const number = digits
    setDigits('')                     // 번호는 시도 즉시 지운다(상태·화면에 남기지 않음)
    setBusy(true)
    setMessage(null)
    setBlocked(null)
    try {
      const { kind, wire } = await opener(text, number)
      const conversion = await api.convertMm2({ wire, receivedKind: kind })
      const receipt = conversion.receipt ?? {}
      if (seen && (seen.has(`id:${receipt.handoff_id}`) || seen.has(`digest:${receipt.content_digest}`))) {
        setMessage(MM2_COPY.duplicate)
        return
      }
      if (!conversion.session) {
        setBlocked(conversion.blocked ?? [])
        return
      }
      seen?.add(`id:${receipt.handoff_id}`)
      seen?.add(`digest:${receipt.content_digest}`)
      if (onImported({ session: conversion.session, conversion }) === false) setMessage(MM2_COPY.errors.FORMAT)
      else setText('')
    } catch (err) {
      if (err instanceof Mm2OpenError) setMessage(MM2_COPY.errors[err.code] ?? MM2_COPY.errors.FORMAT)
      else if (err?.status === 400 || err?.status === 413) setMessage(MM2_COPY.errors.SERVER_INVALID)
      else setMessage(MM2_COPY.errors.SERVER_ERROR)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="sheet doctor-section" onSubmit={submit} data-testid="mm2-import" autoComplete="off">
      <h2>{MM2_COPY.title}</h2>
      <p className="hint">{MM2_COPY.body}</p>
      <label className="field">
        <span>{MM2_COPY.textLabel}</span>
        <textarea rows={4} value={text} onChange={(e) => setText(e.target.value)} disabled={busy || pending}
          spellCheck={false} data-testid="mm2-text" />
      </label>
      <label className="field">
        <span>{MM2_COPY.numberLabel}</span>
        <input type="password" inputMode="numeric" autoComplete="off" value={digits} data-testid="mm2-number"
          onChange={(e) => setDigits(digitsOf(e.target.value))} disabled={busy || pending} />
      </label>
      <button type="submit" className="button button--primary"
        disabled={!text.trim() || digits.length !== 12 || busy || pending}>
        {MM2_COPY.submit}
      </button>
      {busy && <p className="hint" role="status">{MM2_COPY.opening}</p>}
      {message && <p role="alert" data-testid="mm2-message">{message}</p>}
      {blocked && (
        <div role="alert" data-testid="mm2-blocked">
          {blocked.map((code) => <p key={code}>{MM2_COPY.blocked[code] ?? code}</p>)}
        </div>
      )}
    </form>
  )
}
