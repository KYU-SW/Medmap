"""04B-TEMPORAL 필수 반례(실행 전 고정, 2026-11-26). 추상 합성 규칙·시간 조건 — 의학 지식 아님.

각 사례 = 같은 환자의 판단 시점 순서. 단계 = (T0 기준 분, 원 사건, 범위, 지식 키, 기대, 재사용 기대).
기대 키: fact:<개념> 사실 값 / claim:<결론> 논증 상태('!X' = X 가 아님) / final:<행동> 최종 범주(None = 권고·검토 없음) / safety:<행동> 안전 상태
재사용 기대(증분 신규 방식, 단계별): ALL = 재계산 규칙 0, PARTIAL = 0 < 재계산 < 선택, NONE = 재사용 0(재설정 포함). dict 면 방식별.
모든 단계의 1차 기대: 모든 방식 결과 = 같은 기록의 전체 재계산(TEMP-B0) 결과(compare_t 빈 결과).
"""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta, timezone

import _paths  # noqa: F401
import cases_04a as CA
from cases.abstract_cases import M, R as RULE

T0 = CA.T0
EG = CA.EG


def t(m=0, d=0):
    return T0 + timedelta(minutes=m, days=d)


TIME_SPEC = [{"literal": "tc:s_ge_48h", "kind": "DURATION_SINCE_FIRST", "anchor": "s", "hours": 48},
             {"literal": "tc:lab_valid_6h", "kind": "VALID_WITHIN_LAST", "anchor": "labpos", "hours": 6}]
UNSUP_SPEC = TIME_SPEC + [{"literal": "tc:unsup", "kind": "MOVING_AVERAGE", "anchor": "s", "hours": 1}]


def modules(variant="main"):
    x = [RULE("t1", ("s",), "cue:X"), RULE("t1b", ("t",), "cue:X"), RULE("t2", ("u",), "do:a", exc=("ex",)),
         RULE("t3", ("tc:s_ge_48h",), "sup:X"), RULE("t4", ("tc:lab_valid_6h",), "weak:X"),
         RULE("t5", ("p", "q"), "do:b", cond=("z",) if variant == "cond" else ()),
         RULE("t8", ("egfr_persistent_lt_60_ge_3mo",), "do:d")]
    if variant == "unsup":
        x.append(RULE("t7", ("tc:unsup",), "nonspec:X"))
    y = [RULE("y1", ("v",), "cue:Y"), RULE("y2", ("cue:Y",), "-do:b"), RULE("y3", ("w",), "do:c")]
    ver = "2.0" if variant == "v2" else "1.0"
    return [M("X", "X", x, version=ver), M("Y", "Y", y, cons=[{"id": "K", "type": "MUTEX", "actions": ["do:a", "do:c"]}], version=ver)]


def kb_spec(key):
    return {"main": (modules("main"), TIME_SPEC), "v2": (modules("v2"), TIME_SPEC), "cond": (modules("cond"), TIME_SPEC),
            "unsup": (modules("unsup"), UNSUP_SPEC)}[key]


def E(eid, concept, status="PRESENT", m=-30, pid="P1", **kw):
    kw.setdefault("available_at", t(m))
    kw.setdefault("observed_at", kw["available_at"])
    return CA.E(eid, concept, status, pid=pid, **kw)


def prov(e, **kv):
    return replace(e, provenance=tuple(sorted({**dict(e.provenance), **{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in kv.items()}}.items())))


def base(pid="P1"):
    evs = [E("es", "s", source_doc="d1"), E("et", "t"), E("eu", "u"), E("ep", "p"), E("elab", "labpos", m=-60),
           CA.LAB("g0", "EGFR", 45, EG, days=-120), CA.LAB("g1", "EGFR", 45, EG, days=-1)]
    return [replace(e, patient_id=pid) for e in evs]


def sub(evs, eid, **kw):
    return [replace(e, **kw) if e.event_id == eid else e for e in evs]


def subp(evs, eid, **kv):
    return [prov(e, **kv) if e.event_id == eid else e for e in evs]


def tz9(evs):
    k = timezone(timedelta(hours=9))
    return [replace(e, available_at=e.available_at.astimezone(k) if e.available_at else None,
                    observed_at=e.observed_at.astimezone(k) if e.observed_at else None) for e in evs]


def S(m, evs, expect=None, reuse=None, scope=(), kb="main"):
    return {"at": m, "events": evs, "expect": expect or {}, "reuse": reuse, "scope": scope, "kb": kb}


def cases():
    B = base()
    C = []
    a = lambda cid, items, desc, steps, kb="main": C.append({"id": cid, "items": items, "desc": desc, "steps": steps, "kb": kb})  # noqa: E731
    a("S01", [1, 32], "시간만 변경, 의료정보 동일", [S(0, B), S(60, B, {"claim:cue:X": "ACCEPTED"}, "ALL"), S(240, B, {}, "ALL")])
    g1late = sub(B, "g1", available_at=t(180))
    a("S02", [2, 34], "새 검사 결과 가용(파생 지속 조건 변경)", [S(0, g1late, {"fact:egfr_persistent_lt_60_ge_3mo": "UNKNOWN", "claim:do:d": "!ACCEPTED"}),
                                                    S(180, g1late, {"fact:egfr_persistent_lt_60_ge_3mo": "TRUE", "claim:do:d": "ACCEPTED"}, "PARTIAL")])
    q120 = B + [E("eq", "q", m=120)]
    a("S03", [3], "미래 기록 아직 가용 아님", [S(0, q120, {"fact:q": "UNKNOWN", "claim:do:b": "!ACCEPTED"})])
    a("S04", [4, 11], "미래 기록이 정확히 경계 시점에 가용", [S(119, q120, {"fact:q": "UNKNOWN"}), S(120, q120, {"fact:q": "TRUE", "claim:do:b": "ACCEPTED"}, "PARTIAL"),
                                                     S(121, q120, {"fact:q": "TRUE"}, "ALL")])
    g1c = B + [replace(CA.LAB("g1c", "EGFR", 75, EG, days=-1, minutes=10), available_at=t(60),
                       provenance=(("lab_concept", "EGFR"), ("supersedes", "g1")))]
    a("S05", [5, 6], "검사 결과 수정(미래 정정은 과거 판단에 반영 안 함)",
      [S(0, g1c, {"fact:egfr_persistent_lt_60_ge_3mo": "TRUE"}), S(59, g1c, {"fact:egfr_persistent_lt_60_ge_3mo": "TRUE"}, "ALL"),
       S(60, g1c, {"fact:egfr_persistent_lt_60_ge_3mo": "FALSE", "claim:do:d": "!ACCEPTED"}, "PARTIAL")])
    rs = subp(B, "es", retracted="true", retracted_at=t(60))
    a("S07", [7, 8, 19], "검사 외 정보 철회(미래 철회는 과거에 반영 안 함, 지지 근거 하나만 철회)",
      [S(0, rs, {"fact:s": "TRUE"}), S(60, rs, {"fact:s": "UNKNOWN", "claim:cue:X": "ACCEPTED"}, "PARTIAL")])
    rst = subp(rs, "et", retracted="true", retracted_at=t(60))
    a("S20", [20], "모든 지지 근거 철회", [S(0, rst, {"claim:cue:X": "ACCEPTED"}), S(60, rst, {"claim:cue:X": "!ACCEPTED"}, "PARTIAL")])
    a("S09", [9, 11], "새 정보 없이 시간 조건 만료(경계 직전·경계·직후)",
      [S(0, B, {"fact:tc:lab_valid_6h": "TRUE", "claim:weak:X": "ACCEPTED"}), S(299, B, {"fact:tc:lab_valid_6h": "TRUE"}, "ALL"),
       S(300, B, {"fact:tc:lab_valid_6h": "FALSE", "claim:weak:X": "!ACCEPTED"}, "PARTIAL"), S(301, B, {"fact:tc:lab_valid_6h": "FALSE"}, "ALL")])
    a("S10", [10, 11], "새 정보 없이 지속 기간 충족(경계 직전·경계·직후)",
      [S(2849, B, {"fact:tc:s_ge_48h": "FALSE", "claim:sup:X": "!ACCEPTED"}), S(2850, B, {"fact:tc:s_ge_48h": "TRUE", "claim:sup:X": "ACCEPTED"}, "PARTIAL"),
       S(2851, B, {"fact:tc:s_ge_48h": "TRUE"}, "ALL")])
    a("S12", [12], "시간대만 다른 같은 순간", [S(0, B), S(60, tz9(B), {"claim:cue:X": "ACCEPTED"}, "ALL")])
    bad = sub(sub(B, "es", available_at=t(-30).replace(tzinfo=None), observed_at=t(-30).replace(tzinfo=None)), "eu", available_at=None, observed_at=None)
    a("S13", [13], "잘못된 시간대·시각 누락", [S(0, bad, {"fact:s": "UNKNOWN", "fact:u": "UNKNOWN", "claim:cue:X": "ACCEPTED", "claim:do:a": "!ACCEPTED"})])
    a("S14", [14], "같은 환자 다른 방문", [S(0, B, scope=("V1",)), S(0, B, {}, "NONE", scope=("V2",))])
    a("S15", [15], "다른 환자의 같은 사건 id", [S(0, B), S(0, base("P2"), {}, "NONE")])
    pr = {"TEMP-B2": "PARTIAL", "TEMP-B3": "PARTIAL", "TEMP-B4": "PARTIAL", "TEMP-B5": "ALL"}
    a("S16", [16], "기록 변경·사실 상태 동일", [S(0, B), S(60, sub(B, "es", value=1.0), {"fact:s": "TRUE"}, pr)])
    a("S17", [17], "사실 상태 동일·근거 사건 변경", [S(0, B), S(60, sub(B, "es", event_id="es9"), {"fact:s": "TRUE"}, pr)])
    a("S18", [18], "출처만 변경", [S(0, B), S(60, sub(B, "es", source_doc="d2"), {"fact:s": "TRUE"}, pr)])
    qq = B + [E("eq", "q", "PENDING"), E("eq2", "q", m=60)]
    a("S21", [21], "미확인 → 양성", [S(0, qq, {"fact:q": "UNKNOWN"}), S(60, qq, {"fact:q": "TRUE", "claim:do:b": "ACCEPTED"}, "PARTIAL")])
    cf = B + [E("eq", "q"), prov(E("ev", "v", m=60), retracted="true", retracted_at=t(120))]
    a("S22", [22, 23, 24, 25, 26, 32], "충돌 발생·해소, 새 규칙 활성, 성분 합쳐짐·분리, 변경 없는 성분 재사용",
      [S(0, cf, {"claim:do:b": "ACCEPTED", "claim:cue:Y": "!ACCEPTED"}), S(60, cf, {"claim:cue:Y": "ACCEPTED", "claim:do:b": "UNDECIDED"}, "PARTIAL"),
       S(120, cf, {"claim:do:b": "ACCEPTED", "claim:cue:Y": "!ACCEPTED"}, "PARTIAL")])
    w = B + [E("ew", "w", m=60)]
    a("S27", [27], "행동 조합 안전 상태 변경", [S(0, w, {"final:do:a": "REC"}), S(60, w, {"final:do:a": "REVIEW", "safety:do:a": "CONFLICT_REVIEW"}, "PARTIAL")])
    a("S28", [28], "지식 버전 변경", [S(0, B), S(60, B, {}, "NONE", kb="v2")])
    pq = B + [E("eq", "q")]
    a("S29", [29], "버전 같고 지식 내용 변경", [S(0, pq, {"claim:do:b": "ACCEPTED"}), S(60, pq, {"claim:do:b": "!ACCEPTED"}, "NONE", kb="cond")])
    a("S30", [30], "판단 시점 역행", [S(0, B), S(300, B), S(60, B, {"fact:tc:lab_valid_6h": "TRUE"}, "NONE")])
    multi = B + [E("eq", "q", m=120)]
    multi = sub(multi, "g1", available_at=t(180))
    a("S31", [31], "여러 번 연속 시간 변경", [S(m, multi) for m in range(0, 601, 30)])
    g0c = B + [replace(CA.LAB("g0c", "EGFR", 45, EG, days=-120, minutes=10), available_at=t(60), provenance=(("lab_concept", "EGFR"), ("supersedes", "g0")))]
    a("S33", [33], "파생 근거의 원본 사건 정정(값 동일)", [S(0, g0c, {"fact:egfr_persistent_lt_60_ge_3mo": "TRUE"}),
                                                S(60, g0c, {"fact:egfr_persistent_lt_60_ge_3mo": "TRUE"}, {"TEMP-B2": "PARTIAL", "TEMP-B3": "PARTIAL", "TEMP-B4": "PARTIAL"})])
    a("S35", [35], "04B-FIX 시간 누수 반례(같은 시점, 가용 시점 정정)", [S(0, B), S(0, sub(B, "es", available_at=t(30)), {"fact:s": "UNKNOWN", "claim:cue:X": "ACCEPTED"}, "PARTIAL")])
    a("S36", [], "지원하지 않는 시간 연산(보수적 재평가)", [S(0, B, kb="unsup"), S(60, B, {"fact:tc:unsup": "UNKNOWN"},
                                                                    {"TEMP-B2": "ALL", "TEMP-B3": "PARTIAL", "TEMP-B4": "PARTIAL", "TEMP-B5": "PARTIAL"}, kb="unsup")],
      kb="unsup")
    return C


COVERAGE = {i: [c["id"] for c in cases() if i in c["items"]] for i in range(1, 36)}
