"""BASE-07B 데이터 누출 방어(실제로 실행을 막거나 검출하는 코드 — 문서 금지 조항이 아님). 표준 라이브러리만.

각 함수는 문제가 있으면 LeakError 를 던지거나 발견 목록을 돌려준다. 변이 시험: tests/test_leak_b07b.py (PLAN §8 의 14종).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path


class LeakError(RuntimeError):
    pass


# ── A. 환자·방문 단위 ──
def patient_overlap(dev: dict, test: dict) -> list:
    """dev/test = {record_id: patient_id}. 같은 환자의 다른 방문·시간별 기록도 중복. 반환: 겹친 환자 목록(정렬)."""
    return sorted(set(dev.values()) & set(test.values()))


def split_integrity(records: list) -> list:
    """records = [(patient_id, split)] (방문·시간별 행 단위). 한 환자가 여러 분할에 걸치면 위반."""
    seen = {}
    for p, s in records:
        seen.setdefault(p, set()).add(s)
    return sorted(p for p, ss in seen.items() if len(ss) > 1)


def require_no_patient_overlap(dev: dict, test: dict):
    ov = patient_overlap(dev, test)
    if ov:
        raise LeakError(f"PATIENT_OVERLAP:{len(ov)}")


# ── B. 증례 단위(정확·유사 중복) ──
_NUM = re.compile(r"\d+(?:\.\d+)?")
_TOK = re.compile(r"[a-z]+")


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower()).strip()


def exact_hash(t: str) -> str:
    return hashlib.sha256(_norm(t).encode()).hexdigest()


def numeric_signature(t: str) -> frozenset:
    """검사값·나이 등 수치 묶음 — 문장을 바꿔 써도 수치 패턴은 남는다."""
    return frozenset(_NUM.findall(t))


def shingles(t: str, k: int = 3) -> set:
    w = _TOK.findall(t.lower())
    return {" ".join(w[i:i + k]) for i in range(max(0, len(w) - k + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a or b) else 0.0


def case_duplicates(dev: dict, test: dict, num_thr: float = 0.8, min_nums: int = 4, txt_thr: float = 0.5) -> list:
    """dev/test = {case_id: text}. 반환 [(dev_id, test_id, kind)] kind ∈ EXACT·NUMERIC_PATTERN·TEXT_NEAR."""
    out = []
    dh = {exact_hash(t): k for k, t in dev.items()}
    dn = {k: numeric_signature(t) for k, t in dev.items()}
    ds = {k: shingles(t) for k, t in dev.items()}
    for tk, tt in test.items():
        h = exact_hash(tt)
        if h in dh:
            out.append((dh[h], tk, "EXACT"))
            continue
        tn, ts = numeric_signature(tt), shingles(tt)
        for dk in dev:
            if len(tn) >= min_nums and len(dn[dk]) >= min_nums and jaccard(tn, dn[dk]) >= num_thr:
                out.append((dk, tk, "NUMERIC_PATTERN"))
            elif jaccard(ts, ds[dk]) >= txt_thr:
                out.append((dk, tk, "TEXT_NEAR"))
    return out


def doi_overlap(a: dict, b: dict) -> list:
    """{case_id: doi/pmcid} 끼리 같은 출처."""
    ib = {}
    for k, v in b.items():
        if v:
            ib.setdefault(v.strip().lower(), []).append(k)
    return [(k, kb) for k, v in a.items() if v for kb in ib.get(v.strip().lower(), [])]


# ── C. 미래 정보 ──
def require_no_future(items: list, T, time_keys=("collected_at", "available_at")):
    """판단 시점 T 이후 채취·가용 항목이 입력에 있으면 차단. 시간 정보가 없으면(None) 가용 시각을 만들지 않고 차단."""
    for it in items:
        for k in time_keys:
            if k in it:
                t = it[k]
                if t is None:
                    raise LeakError(f"TIME_UNKNOWN:{it.get('rid')}:{k}")
                if t > T:
                    raise LeakError(f"FUTURE_INFO:{it.get('rid')}:{k}")


# 1차 'primary.?diagnosis' 는 ER-REASON 'primaryeddiagnosisname' 을 놓침(변이 시험 05 실패, 2026-11-30 추론 동결 전 수정 — 이 함수는 RUN_B07B_02 추론에서 호출 안 함)
DISCHARGE_PAT = re.compile(r"(discharge|퇴원|진단|diagnos|icd|dx_?code|dxupdate|dxtrajectory|rationale|disposition|outcome)", re.I)


def require_no_discharge_info(columns: list, values: list = ()):
    bad = [c for c in columns if DISCHARGE_PAT.search(str(c))] + [v for v in values if isinstance(v, str) and re.search(r"\b(N17|N18|584|585)\.?\d*\b", v)]
    if bad:
        raise LeakError(f"DISCHARGE_OR_DX_IN_INPUT:{bad[:3]}")


# ── D. 정답·가설 ──
LABEL_PAT = re.compile(r"(human|machine|vote|comment|label|truth|gold|stage|reference|answer|expert|adjudicat)", re.I)
LABEL_FILE_TOKENS = {"aki", "ckd", "akd", "copd", "pe", "t2d", "positive", "negative", "pos", "neg", "label", "labels", "gold", "truth", "vote", "expert",
                     "stage0", "stage1", "stage2", "stage3", "case", "control"}


def _label_file_hint(name: str) -> bool:
    """파일명을 영숫자 토큰으로 나눠 정답 암시 토큰과 비교(부분 문자열 아님 — 1차는 'pyaki' 의 'aki' 를 오검출, RUN_B07B_01 실패)."""
    toks = [t.lower() for t in re.split(r"[^A-Za-z0-9]+", Path(name).stem) if t]
    return any(t in LABEL_FILE_TOKENS for t in toks) or any(re.fullmatch(r"stage\d", t) for t in toks)


def require_input_columns(columns: list, allowed: tuple):
    extra = [c for c in columns if c not in allowed]
    if extra:
        raise LeakError(f"NON_ALLOWED_INPUT_COLUMN:{extra}")
    lab = [c for c in columns if LABEL_PAT.search(c)]
    if lab:
        raise LeakError(f"LABEL_LIKE_COLUMN:{lab}")


def require_opaque_ids(ids: list, filenames: list = ()):
    """정답을 암시하는 식별자·파일명 차단(불투명 키 K+hex 만 허용)."""
    bad = [i for i in ids if not re.fullmatch(r"K[0-9a-f]{10}", str(i))] + [f for f in filenames if _label_file_hint(f)]
    if bad:
        raise LeakError(f"LABEL_HINT_IN_ID_OR_FILENAME:{bad[:3]}")


def require_hypothesis_independent(hyp_by_case: dict, label_by_case: dict):
    """가설 배정이 정답과 무관한지: 사례마다 가설이 다르면서 정답 범주와 완전히 같은 분할을 만들면 차단(정답 유도 가설).
    가장 단순한 안전 조건 = 가설이 모든 사례에서 같거나 없다. 다르면 정답과의 대응을 검사한다."""
    hs = set(map(json.dumps, (hyp_by_case.get(k) for k in hyp_by_case)))
    if len(hs) <= 1:
        return
    m = {}
    for k, h in hyp_by_case.items():
        m.setdefault(json.dumps(h), set()).add(label_by_case.get(k))
    if all(len(v) == 1 for v in m.values()):
        raise LeakError("HYPOTHESIS_DERIVED_FROM_LABEL")


def require_no_self_support(review_outputs: list):
    """MedMap 검토 출력의 hypothesis_leaks(hyp_guard_b06 @HYP 경로 추적) 가 하나라도 있으면 차단."""
    n = sum(len(v.get("hypothesis_leaks") or []) if isinstance(v, dict) else int(v) for v in review_outputs)
    if n:
        raise LeakError(f"HYPOTHESIS_SELF_SUPPORT:{n}")


# ── E. 정답 파일 접근 차단(추론 프로세스) ──
def block_paths(prefixes: list):
    """sys.addaudithook — 추론 프로세스가 정답 폴더의 파일을 열면 즉시 예외. 되돌릴 수 없다(프로세스 끝까지)."""
    pre = [str(Path(p).resolve()) for p in prefixes]

    def hook(event, args):
        if event == "open" and args and isinstance(args[0], (str, bytes, Path)):
            p = args[0].decode() if isinstance(args[0], bytes) else str(args[0])
            try:
                rp = str(Path(p).resolve())
            except (OSError, ValueError):
                rp = p
            if any(rp == x or rp.startswith(x + "/") for x in pre):
                raise LeakError(f"LABEL_FILE_ACCESS_BLOCKED:{Path(rp).name}")
        if event in ("os.listdir", "os.scandir") and args:
            p = str(args[0]) if args[0] is not None else ""
            if any(str(Path(p).resolve()).startswith(x) for x in pre):
                raise LeakError("LABEL_DIR_LISTING_BLOCKED")
    sys.addaudithook(hook)


# ── E. 동결 해시 ──
def sha256_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def freeze(files: list, extra: dict) -> dict:
    return {"files": {str(f): sha256_file(f) for f in files}, "extra": extra}


def verify_freeze(manifest: dict):
    bad = [f for f, h in manifest["files"].items() if not Path(f).exists() or sha256_file(f) != h]
    if bad:
        raise LeakError(f"FROZEN_HASH_MISMATCH:{[Path(b).name for b in bad]}")


# ── E. 분모·전처리 ──
def require_complete(pred_keys: set, expected_keys: set):
    missing = expected_keys - pred_keys
    extra = pred_keys - expected_keys
    if missing or extra:
        raise LeakError(f"DENOMINATOR_MISMATCH:missing={len(missing)}:extra={len(extra)}")


def require_stats_source(stats_meta: dict, test_partitions: set):
    """전처리 통계(평균·분위수·단위 변환 상수 등)의 추정 자료가 시험 분할이면 차단. 상수(지침·UCUM)만 쓰면 source='CONSTANT'."""
    src = stats_meta.get("source")
    if src is None or src in test_partitions:
        raise LeakError(f"PREPROCESS_STATS_FROM_TEST_OR_UNKNOWN:{src}")
