"""팀 환자 앱 QR/파일 암호 형식(MM1·MM2·MM2F)의 Python 구현.

원본 규격: Medmap_minwoo docs/QR_FORMAT.md(MM1), 개인 사본 docs/CLINICAL_HANDOFF_V2.md(MM2·MM2F), apps/web/src/qrCrypto.ts.
  <PREFIX><base64url( salt[16] | iv[12] | AES-256-GCM( deflate-raw( UTF-8 ) ) )>
  key = PBKDF2-HMAC-SHA256(12자리 숫자 ASCII, salt, 600,000) → 256 bit
  MM1: AAD 없음 / MM2·MM2F: 접두어를 AAD 로 묶음(접두어를 바꾸면 열리지 않음)

용도: 교차 구현 검증(팀 TS 가 만든 벡터를 Python 이 여는지)과 PC 쪽 시연·시험. 실제 제품 흐름은 기기 안에서 연다.
오류 메시지에 번호·내용을 넣지 않는다.
"""
from __future__ import annotations

import base64
import os
import re
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MM1 = "MM1."
MM2 = "MM2."
MM2F = "MM2F."
KEY_DIGITS = 12
PBKDF2_ROUNDS = 600_000
_BOUND = {MM1: False, MM2: True, MM2F: True}


class MMCryptoError(Exception):
    """code 만 담는다(번호·평문 비포함)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def received_kind(text: str) -> str:
    """접두어만으로 종류 판정(팀 receivedKind 와 같은 규칙)."""
    t = text.strip()
    if t.startswith(MM1):
        return "summary_v1"
    if t.startswith(MM2F):
        return "handoff_file"
    if t.startswith(MM2):
        return "handoff_qr"
    if re.match(r"^MM\d+F?\.", t):
        return "unsupported_version"
    return "unknown"


def _digits(number: str) -> bytes:
    d = re.sub(r"\D", "", number or "")
    if len(d) != KEY_DIGITS:
        raise MMCryptoError("KEY_NUMBER_LENGTH")
    return d.encode("ascii")


def _key(number: str, salt: bytes) -> bytes:
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ROUNDS).derive(_digits(number))


def _b64u_decode(text: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9_-]*", text):
        raise MMCryptoError("CORRUPT")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except Exception:
        raise MMCryptoError("CORRUPT") from None


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def unseal(prefix: str, sealed_text: str, number: str) -> str:
    if prefix not in _BOUND:
        raise MMCryptoError("UNKNOWN_PREFIX")
    text = sealed_text.strip()
    if not text.startswith(prefix):
        raise MMCryptoError("WRONG_KIND")
    raw = _b64u_decode(text[len(prefix):])
    if len(raw) < 16 + 12 + 16:
        raise MMCryptoError("CORRUPT")
    salt, iv, body = raw[:16], raw[16:28], raw[28:]
    try:
        packed = AESGCM(_key(number, salt)).decrypt(iv, body, prefix.encode("ascii") if _BOUND[prefix] else None)
    except InvalidTag:
        raise MMCryptoError("WRONG_NUMBER_OR_TAMPERED") from None
    try:
        plain = zlib.decompress(packed, wbits=-15)
        return plain.decode("utf-8", errors="strict")
    except Exception:
        raise MMCryptoError("CORRUPT_PAYLOAD") from None


def seal(prefix: str, plain: str, number: str, *, salt: bytes | None = None, iv: bytes | None = None) -> str:
    """시험용 봉인(팀 seal 과 같은 바이트 구조)."""
    if prefix not in _BOUND:
        raise MMCryptoError("UNKNOWN_PREFIX")
    salt = salt or os.urandom(16)
    iv = iv or os.urandom(12)
    comp = zlib.compressobj(wbits=-15)
    packed = comp.compress(plain.encode("utf-8")) + comp.flush()
    body = AESGCM(_key(number, salt)).encrypt(iv, packed, prefix.encode("ascii") if _BOUND[prefix] else None)
    return prefix + _b64u_encode(salt + iv + body)


def open_any(text: str, number: str) -> tuple[str, str]:
    """(kind, 평문). MM1 은 요약 글, MM2/MM2F 는 wire JSON 문자열."""
    kind = received_kind(text)
    prefix = {"summary_v1": MM1, "handoff_qr": MM2, "handoff_file": MM2F}.get(kind)
    if prefix is None:
        raise MMCryptoError("UNSUPPORTED_VERSION" if kind == "unsupported_version" else "NOT_MEDMAP")
    return kind, unseal(prefix, text, number)
