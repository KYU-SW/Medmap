// 환자 앱 구조화 인계(MM2·MM2F)를 의사 브라우저 안에서 연다. 12자리 번호는 이 함수 밖으로 나가지 않는다
// (서버·URL·저장소·콘솔 어디에도 보내거나 남기지 않음). 규격: 팀 docs/CLINICAL_HANDOFF_V2.md, qrCrypto.ts(읽기만 참고, 복사 아님).
//   MM2.<base64url( salt[16] | iv[12] | AES-256-GCM( deflate-raw( UTF-8 wire JSON ) ) )>, AAD = 접두어
//   key = PBKDF2-HMAC-SHA256(12자리 숫자 ASCII, salt, 600,000) → AES-256
// 여기서는 복호화와 '형식·버전' 1차 확인만 한다. counts·digest·필수값 검사는 서버의 기존 검사(check_handoff)가 다시 한다.
// MM1(요약 글)은 구조화 자료가 아니므로 열지 않고 종류만 알려 준다(같은 규격으로 처리하지 않음).

export const MM1 = 'MM1.'
export const MM2 = 'MM2.'
export const MM2F = 'MM2F.'
export const KEY_DIGITS = 12
export const PBKDF2_ROUNDS = 600_000
export const WIRE_FORMAT = 'mmh'
export const HANDOFF_VERSION = 2

export class Mm2OpenError extends Error {
  constructor(code) {
    super(code)               // 메시지는 고정 코드뿐 — 번호·내용을 담지 않는다
    this.name = 'Mm2OpenError'
    this.code = code
  }
}

export function receivedKind(text) {
  const t = String(text ?? '').trim()
  if (!t) return 'empty'
  if (t.startsWith(MM1)) return 'summary_v1'
  if (t.startsWith(MM2F)) return 'handoff_file'
  if (t.startsWith(MM2)) return 'handoff_qr'
  if (/^MM\d+F?\./.test(t)) return 'unsupported_version'
  return 'unknown'
}

export const keyDigits = (number) => String(number ?? '').replace(/\D/g, '')

function fromBase64Url(text) {
  if (!/^[A-Za-z0-9_-]+$/.test(text)) throw new Mm2OpenError('CORRUPT')
  const b64 = text.replace(/-/g, '+').replace(/_/g, '/')
  try {
    return Uint8Array.from(atob(b64 + '='.repeat((4 - (b64.length % 4)) % 4)), (c) => c.charCodeAt(0))
  } catch {
    throw new Mm2OpenError('CORRUPT')
  }
}

async function deriveKey(digits, salt) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(digits), 'PBKDF2', false, ['deriveKey'])
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: PBKDF2_ROUNDS }, base,
    { name: 'AES-GCM', length: 256 }, false, ['decrypt'])
}

async function inflateRaw(bytes) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'))
  return new Uint8Array(await new Response(stream).arrayBuffer())
}

/** {kind, wire}. kind 는 handoff_qr | handoff_file. 실패하면 Mm2OpenError(code). */
export async function openMm2(text, number) {
  const kind = receivedKind(text)
  if (kind === 'empty') throw new Mm2OpenError('EMPTY')
  if (kind === 'summary_v1') throw new Mm2OpenError('MM1_NOT_STRUCTURED')
  if (kind === 'unsupported_version') throw new Mm2OpenError('UNSUPPORTED_VERSION')
  if (kind === 'unknown') throw new Mm2OpenError('NOT_MEDMAP')
  const digits = keyDigits(number)
  if (digits.length !== KEY_DIGITS) throw new Mm2OpenError('KEY_NUMBER_LENGTH')
  const prefix = kind === 'handoff_qr' ? MM2 : MM2F
  const bytes = fromBase64Url(String(text).trim().slice(prefix.length))
  if (bytes.length < 16 + 12 + 16) throw new Mm2OpenError('CORRUPT')
  let packed
  try {
    const key = await deriveKey(digits, bytes.slice(0, 16))
    packed = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: bytes.slice(16, 28), additionalData: new TextEncoder().encode(prefix) }, key, bytes.slice(28))
  } catch {
    throw new Mm2OpenError('WRONG_NUMBER_OR_TAMPERED')
  }
  let wire
  try {
    const json = new TextDecoder('utf-8', { fatal: true }).decode(await inflateRaw(new Uint8Array(packed)))
    wire = JSON.parse(json)
  } catch {
    throw new Mm2OpenError('CORRUPT_PAYLOAD')
  }
  if (!wire || typeof wire !== 'object' || wire.f !== WIRE_FORMAT) throw new Mm2OpenError('FORMAT')
  if (wire.v !== HANDOFF_VERSION) {
    throw new Mm2OpenError(typeof wire.v === 'number' && wire.v > HANDOFF_VERSION ? 'NEWER_VERSION' : 'UNSUPPORTED_VERSION')
  }
  return { kind, wire }
}
