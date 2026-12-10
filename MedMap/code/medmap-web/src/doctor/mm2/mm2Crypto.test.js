// @vitest-environment node
// 브라우저 MM2 복호화: 팀 TS 코드가 만든 합성 벡터(integration/fixtures)를 그대로 여는지 + 오류 코드. 실제 환자 자료 없음.
import vectors from '../../../../integration/fixtures/mm2_vectors_synthetic.json'
import { Mm2OpenError, MM2, MM2F, openMm2, PBKDF2_ROUNDS, receivedKind } from './mm2Crypto.js'

const NUMBER = vectors.number
const enc = new TextEncoder()

// 시험 전용 봉인(팀 seal 과 같은 바이트 구조) — 버전이 다른 wire 를 만들 때만 쓴다
async function seal(prefix, plain, number) {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const base = await crypto.subtle.importKey('raw', enc.encode(number.replace(/\D/g, '')), 'PBKDF2', false, ['deriveKey'])
  const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: PBKDF2_ROUNDS }, base,
    { name: 'AES-GCM', length: 256 }, false, ['encrypt'])
  const packed = new Uint8Array(await new Response(new Blob([enc.encode(plain)]).stream()
    .pipeThrough(new CompressionStream('deflate-raw'))).arrayBuffer())
  const body = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: enc.encode(prefix) }, key, packed))
  const all = new Uint8Array([...salt, ...iv, ...body])
  return prefix + btoa(String.fromCharCode(...all)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}

async function code(promise) {
  try { await promise } catch (e) { expect(e).toBeInstanceOf(Mm2OpenError); return e.code }
  throw new Error('expected failure')
}

test('opens every team-generated vector (QR and file) and returns the wire as sealed', async () => {
  for (const [name, c] of Object.entries(vectors.cases)) {
    const { kind, wire } = await openMm2(c.sealed, NUMBER)
    expect(kind).toBe(name.endsWith('_qr') ? 'handoff_qr' : 'handoff_file')
    expect(wire.f).toBe('mmh')
    expect(wire.d).toBe(c.handoff.contentDigest)
    expect(wire.i).toBe(c.handoff.handoffId)
  }
}, 30000)

test('kinds: MM1 is never treated as MM2', () => {
  expect(receivedKind('MM1.abc')).toBe('summary_v1')
  expect(receivedKind(' MM2.abc')).toBe('handoff_qr')
  expect(receivedKind('MM2F.abc')).toBe('handoff_file')
  expect(receivedKind('MM3.abc')).toBe('unsupported_version')
  expect(receivedKind('')).toBe('empty')
  expect(receivedKind('hello')).toBe('unknown')
})

test('errors carry fixed codes only', async () => {
  const sealed = vectors.cases.full_qr.sealed
  expect(await code(openMm2(sealed, '0000-0000-0000'))).toBe('WRONG_NUMBER_OR_TAMPERED')
  expect(await code(openMm2(sealed, '1234'))).toBe('KEY_NUMBER_LENGTH')
  const i = Math.floor(sealed.length / 2)
  expect(await code(openMm2(sealed.slice(0, i) + (sealed[i] === 'A' ? 'B' : 'A') + sealed.slice(i + 1), NUMBER))).toBe('WRONG_NUMBER_OR_TAMPERED')
  expect(await code(openMm2(MM2F + sealed.slice(MM2.length), NUMBER))).toBe('WRONG_NUMBER_OR_TAMPERED')   // 접두어 바꿔치기
  expect(await code(openMm2('MM2.@@@', NUMBER))).toBe('CORRUPT')
  expect(await code(openMm2('MM2.abcd', NUMBER))).toBe('CORRUPT')
  expect(await code(openMm2('MM1.abcd', NUMBER))).toBe('MM1_NOT_STRUCTURED')
  expect(await code(openMm2('MM3.abcd', NUMBER))).toBe('UNSUPPORTED_VERSION')
  expect(await code(openMm2('   ', NUMBER))).toBe('EMPTY')
  expect(await code(openMm2('hello', NUMBER))).toBe('NOT_MEDMAP')
  try { await openMm2(sealed, '0000-0000-0000') } catch (e) { expect(e.message).not.toContain('0000') }
}, 30000)

test('newer or broken wire versions are refused in the browser before the server', async () => {
  expect(await code(openMm2(await seal(MM2, JSON.stringify({ f: 'mmh', v: 3 }), NUMBER), NUMBER))).toBe('NEWER_VERSION')
  expect(await code(openMm2(await seal(MM2, JSON.stringify({ f: 'other', v: 2 }), NUMBER), NUMBER))).toBe('FORMAT')
  expect(await code(openMm2(await seal(MM2, 'not json', NUMBER), NUMBER))).toBe('CORRUPT_PAYLOAD')
}, 30000)
