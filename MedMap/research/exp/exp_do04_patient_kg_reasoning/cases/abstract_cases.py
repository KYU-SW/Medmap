"""필수 구조 검증 사례 26종(사양 §17) + 보조 사례. **추상 합성 규칙 — 의학 지식·의학적 정답 아님.**

개념 이름은 의미 없는 기호(s_*, t_*, c_*, X, Y, Z)다. 기대값(expect)은 '이 알고리즘 정의상 구조적으로 나와야 하는 결과'를 실행 전에 적은 것이다.
구현자 자신이 만든 사례이므로 통과해도 독립 성능 검증이 아니다(VERIFIER_CASES.md 에 별도 검증 담당 반례 자리를 둔다).
"""
from __future__ import annotations

import random
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from md04.model import module_from_dict  # noqa: E402
from md04.patient import Event, PatientRecord  # noqa: E402

T0 = datetime(2100, 1, 1, 12, 0, tzinfo=timezone.utc)
SRC = {"id": "SYN", "note": "추상 합성 규칙 — 의학 지식 아님"}
PRIO_SRC = "SYN 합성 우선순위(알고리즘 경계 시험용, 의학 근거 아님)"


def t(m):
    return T0 + timedelta(minutes=m)


def R(rid, prem=(), concl="", cond=(), exc=(), kind="DEFEASIBLE", alert=None, prio=(), status="ACTIVE", dep=()):
    d = {"id": rid, "kind": kind, "premises": list(prem), "conditions": list(cond), "conclusion": concl, "exceptions": list(exc),
         "status": status, "source": SRC, "depends_on": list(dep)}
    if prio:
        d["priority_over"] = list(prio)
        d["priority_source"] = PRIO_SRC
    d["alert"] = concl.startswith(("cue:", "sup:", "weak:", "do:")) if alert is None else alert
    return d


def M(mid, D, rules, cons=(), version="1.0", cmap=None, rel=()):
    return module_from_dict({"module_id": mid, "version": version, "disease_concept": D, "rules": rules, "synthetic": True,
                             "constraints": [dict(c, source=SRC) for c in cons], "concept_map": cmap or {}, "concept_relations": list(rel),
                             "meta": {"validation": "SYNTHETIC_ONLY"}})


def E(eid, concept, status="PRESENT", pid="P1", **kw):
    kw.setdefault("available_at", t(-30))
    kw.setdefault("observed_at", kw["available_at"])
    return Event(eid, pid, concept, status, **kw)


def REC(events, pid="P1", as_of=T0):
    return PatientRecord(pid, as_of, tuple(events))


@dataclass
class Case:
    cid: str
    title: str
    modules: list
    record: object
    expect: list = field(default_factory=list)      # (설명, 검사함수(ctx) -> bool)
    updates: list = field(default_factory=list)     # 증분 갱신용 [(설명, events)]
    tags: tuple = ()
    note: str = ""


def st(ctx, method, mid):
    return ctx[method].decisions[mid].status


def ev_of(ctx, method, mid, rid):
    return ctx[method].rule_evals.get((mid, rid))


# ── 공통 기본 모듈 ───────────────────────────────────────────────────────────────
def mod_x(**kw):
    return M("X", "X", [R("x_dx", ("dx:X",), "rec:X", kind="STRICT"), R("x_cue", ("s_shared",), "cue:X"),
                        R("x_lab", ("t_lab_pos",), "cue:X", cond=("c_lab_ok",)), R("x_weak", ("t_lab_neg",), "weak:X", cond=("c_low_pretest",))],
             **kw)


def mod_y(**kw):
    return M("Y", "Y", [R("y_dx", ("dx:Y",), "rec:Y", kind="STRICT"), R("y_cue", ("s_shared",), "cue:Y"), R("y_lab", ("t_lab_pos",), "sup:Y"),
                        R("y_cue2", ("s_y_only",), "cue:Y")], **kw)


def cases() -> list:
    C = []
    # 1 공통 증상
    C.append(Case("C01", "두 질병의 공통 증상", [mod_x(), mod_y()], REC([E("e1", "s_shared")]),
                  [("X·Y 모두 공통 증상으로 검토 단서", lambda c: st(c, "B5", "X") == "SUPPORTED" and st(c, "B5", "Y") == "SUPPORTED"),
                   ("사건 1개를 두 모듈이 공유(중복 계산 없음)", lambda c: c["B5"].evidence_deps["shared_events"].get("e1") == ["X", "Y"])]))
    # 2 같은 검사, 다른 질병
    C.append(Case("C02", "서로 다른 질병에서 사용하는 동일 검사", [mod_x(), mod_y()], REC([E("e1", "t_lab_pos", kind="LAB"), E("e2", "c_lab_ok")]),
                  [("X 는 조건 충족으로 단서, Y 는 지지 — 귀속 각각 유지",
                    lambda c: c["B5"].established.get("X/x_lab") and c["B5"].established.get("Y/y_lab")),
                   ("관측값 자체는 공유", lambda c: c["B5"].evidence_deps["shared_events"].get("e1") == ["X", "Y"])]))
    # 3 기존 질병 + 새 질병
    C.append(Case("C03", "기존 질병과 새로운 질병의 동시 존재", [mod_x(), mod_y()], REC([E("d1", "dx:X", kind="DIAGNOSIS", available_at=t(-99999)),
                                                                                 E("e2", "s_y_only")]),
                  [("둘 다 유지(공존 F, 충돌 아님)", lambda c: st(c, "B5", "X") == "SUPPORTED" and st(c, "B5", "Y") == "SUPPORTED"
                    and "F" in {x["type"] for x in c["B5"].conflicts} and not {"A", "D", "E"} & {x["type"] for x in c["B5"].conflicts}),
                   ("기존 질병 때문에 새 질병 검토 근거가 사라지지 않음", lambda c: c["B5"].established.get("Y/y_cue2"))]))
    # 4 검사 미시행
    C.append(Case("C04", "검사를 하지 않은 경우", [mod_x()], REC([E("e1", "t_lab_neg", "NOT_PERFORMED", kind="LAB"), E("e2", "c_low_pretest")]),
                  [("약화 규칙 미발화(미시행 ≠ 음성)", lambda c: ev_of(c, "B3", "X", "x_weak").firing == "NOT_FIRED_UNKNOWN"),
                   ("질병 약화·배제 없음", lambda c: st(c, "B5", "X") not in ("WEAKENED", "EXCLUDED")),
                   ("사유 NOT_PERFORMED 보존", lambda c: c["rec"].fact("t_lab_neg").reason == "NOT_PERFORMED")]))
    # 5 결과 대기
    C.append(Case("C05", "검사 결과가 아직 나오지 않은 경우", [mod_x()], REC([E("e1", "t_lab_neg", "PENDING", kind="LAB"), E("e2", "c_low_pretest")]),
                  [("대기 사유 보존·미발화", lambda c: c["rec"].fact("t_lab_neg").reason == "PENDING"
                    and ev_of(c, "B3", "X", "x_weak").firing == "NOT_FIRED_UNKNOWN"),
                   ("주장 INSUFFICIENT_INFORMATION", lambda c: c["B5"].claims.get("weak:X") == "INSUFFICIENT_INFORMATION")]))
    # 6 결과 있음, 적용 조건 부족
    C.append(Case("C06", "검사 결과는 있지만 적용 조건이 부족한 경우", [mod_x()], REC([E("e1", "t_lab_neg", kind="LAB")]),
                  [("약화 규칙 PENDING", lambda c: ev_of(c, "B3", "X", "x_weak").activation == "PENDING"),
                   ("논증 A(약화) 미구성 → INSUFFICIENT_INFORMATION, 반대 가설 확진 없음",
                    lambda c: c["B5"].claims.get("weak:X") == "INSUFFICIENT_INFORMATION" and st(c, "B5", "X") != "SUPPORTED")]))
    # 7 비적용 규칙
    C.append(Case("C07", "환자에게 적용되지 않는 규칙", [mod_x()], REC([E("e1", "t_lab_neg", kind="LAB"), E("e2", "c_low_pretest", "ABSENT")]),
                  [("INACTIVE + 이유 기록(전체 그래프 평가)", lambda c: ev_of(c, "B1", "X", "x_weak").activation == "INACTIVE"
                    and ev_of(c, "B1", "X", "x_weak").reason == "CONDITION_FALSE"),
                   ("실행 그래프(B2 추출)에서는 제외", lambda c: ev_of(c, "B2", "X", "x_weak") is None),
                   ("원본 모듈에는 규칙 유지", lambda c: any(r.rule_id == "x_weak" for r in c["modules"][0].rules))]))
    # 8 적용 조건 만족
    C.append(Case("C08", "적용 조건을 만족하는 규칙", [mod_x()], REC([E("e1", "t_lab_neg", kind="LAB"), E("e2", "c_low_pretest")]),
                  [("ACTIVE·발화 → WEAKENED(배제 아님)", lambda c: st(c, "B5", "X") == "WEAKENED" and c["B5"].dispositions["X"] == "HELD_WEAKENED")]))
    # 9 규칙 적용 불가지만 후보 유지
    C.append(Case("C09", "규칙을 적용할 수 없지만 질병 후보는 유지", [mod_x()], REC([E("e1", "t_lab_pos", kind="LAB"), E("e2", "s_shared")]),
                  [("x_lab PENDING(조건 미확인)인데 다른 근거로 후보 유지", lambda c: ev_of(c, "B3", "X", "x_lab").activation == "PENDING"
                    and c["B5"].dispositions["X"] == "RETAINED")]))
    # 10 기록 충돌
    C.append(Case("C10", "실제 관측 기록 간 충돌", [mod_x()], REC([E("e1", "s_shared"), E("e2", "s_shared", "ABSENT")]),
                  [("충돌 유형 A·검토 요청", lambda c: "A" in {x["type"] for x in c["B5"].conflicts} and c["B5"].decisions["X"].review_required),
                   ("B3·B5 모두 CONFLICT(한쪽 선택 안 함)", lambda c: st(c, "B3", "X") == "CONFLICT" and st(c, "B5", "X") == "CONFLICT")]))
    # 11 지지 + 약화 공존
    C.append(Case("C11", "지지 근거와 약화 근거의 공존", [mod_x()], REC([E("e1", "s_shared"), E("e2", "t_lab_neg", kind="LAB"),
                                                                       E("e3", "c_low_pretest")]),
                  [("공존 유형 B, 공격 관계 0(논리 모순 아님)", lambda c: "B" in {x["type"] for x in c["B5"].conflicts}
                    and c["B5"].af_stats["attacks"] == 0),
                   ("상태 표기는 03A 정의 CONFLICT(검토) — 질병 제거 없음", lambda c: st(c, "B5", "X") == "CONFLICT"
                    and c["B5"].dispositions["X"] == "RETAINED")]))
    # 12 같은 사건 중복 기록
    C.append(Case("C12", "같은 사건의 중복 기록", [mod_x()], REC([E("e1", "s_shared", source_event_key="EV-1", source_doc="docA"),
                                                                  E("e2", "s_shared", source_event_key="EV-1", source_doc="docB")]),
                  [("중복 1건 병합·근거 사건 1개", lambda c: c["rec"].merged_duplicates == [("e1", "e2")]
                    and c["rec"].fact("s_shared").events == ("e1",))]))
    # 13 다른 시점 동일 증상
    C.append(Case("C13", "다른 시점에 발생한 동일 증상", [mod_x()],
                  REC([E("e_old", "s_shared", temporality="HISTORICAL", available_at=t(-525600)), E("e_now", "s_shared")]),
                  [("다른 사건으로 유지, 현재 사건만 근거", lambda c: c["rec"].fact("s_shared").events == ("e_now",)
                    and not c["rec"].merged_duplicates)]))
    C.append(Case("C13b", "과거 증상만 있는 경우", [mod_x()], REC([E("e_old", "s_shared", temporality="HISTORICAL", available_at=t(-525600))]),
                  [("과거 소견은 현재 근거 아님(U, HISTORICAL_NOT_CURRENT)", lambda c: c["rec"].fact("s_shared").reason == "HISTORICAL_NOT_CURRENT"
                    and st(c, "B5", "X") != "SUPPORTED")]))
    # 14 같은 문서 두 관측
    C.append(Case("C14", "서로 다른 두 관측값이 같은 문서에 존재", [mod_x(), mod_y()],
                  REC([E("e1", "s_shared", source_doc="docA"), E("e2", "s_y_only", source_doc="docA")]),
                  [("병합하지 않음 + SAME_SOURCE_DOC 의존 표시", lambda c: not c["rec"].merged_duplicates
                    and c["B5"].evidence_deps["same_source_doc_groups"].get("docA") == ["e1", "e2"])]))
    # 15 새 정보 → 활성화
    C.append(Case("C15", "새로운 정보가 들어와 기존 규칙이 활성화", [mod_x()], REC([E("e1", "t_lab_neg", kind="LAB")]),
                  [("갱신 전 PENDING", lambda c: ev_of(c, "B3", "X", "x_weak").activation == "PENDING")],
                  updates=[("적용 조건 확인", [E("u1", "c_low_pretest", available_at=t(-5))])], tags=("INCREMENTAL",)))
    # 16 새 정보 → 비활성화(예외)
    C.append(Case("C16", "새로운 정보가 들어와 기존 규칙이 비활성화", [M("X", "X", [R("x_do", ("s_shared",), "do:a", exc=("c_exc",))])],
                  REC([E("e1", "s_shared")]),
                  [("갱신 전 권고 성립", lambda c: c["B5"].claims.get("do:a") == "ACCEPTED")],
                  updates=[("출처 있는 예외 성립", [E("u1", "c_exc", available_at=t(-5))]), ("예외 기록 철회(ABSENT 추가 → 충돌)", [])],
                  tags=("INCREMENTAL",)))
    # 17 양립 불가 권고
    mx = M("X", "X", [R("x_do", ("s_shared",), "do:a")])
    my = M("Y", "Y", [R("y_do", ("s_y_only",), "do:b")], cons=[{"id": "K1", "type": "MUTEX", "actions": ["do:a", "do:b"]}])
    C.append(Case("C17", "실제로 양립할 수 없는 권고", [mx, my], REC([E("e1", "s_shared"), E("e2", "s_y_only")]),
                  [("B3 는 둘 다 권고(탐지 못 함)", lambda c: c["B3"].actions == {"do:a": "RECOMMENDED", "do:b": "RECOMMENDED"}),
                   ("B4 최대 실행 가능 조합 2개(순위 없음)", lambda c: c["B4"].csp.maximal_feasible == [["do:a"], ["do:b"]]),
                   ("B6 둘 다 UNDECIDED + preferred 2개", lambda c: set(c["B6"].actions.values()) == {"UNDECIDED_REVIEW"}
                    and c["B6"].af_stats["preferred_extensions"] == 2),
                   ("충돌 유형 D", lambda c: "D" in {x["type"] for x in c["B6"].conflicts})]))
    # 18 우선순위 근거 없는 충돌
    C.append(Case("C18", "우선순위 근거가 없는 충돌", [M("X", "X", [R("x_do", ("s_shared",), "do:a")]), M("Y", "Y", [R("y_dont", ("s_y_only",), "-do:a")])],
                  REC([E("e1", "s_shared"), E("e2", "s_y_only")]),
                  [("B3 CONFLICT_UNRESOLVED", lambda c: c["B3"].actions.get("do:a") == "CONFLICT_UNRESOLVED"),
                   ("B5 임의 승자 없음(UNDECIDED)", lambda c: c["B5"].claims.get("do:a") == "UNDECIDED" and c["B5"].claims.get("-do:a") == "UNDECIDED"),
                   ("preferred 2개(복수 타당 조합)", lambda c: c["B5"].af_stats["preferred_extensions"] == 2)]))
    C.append(Case("C18P", "출처 있는 우선순위가 있는 충돌", [M("X", "X", [R("x_do", ("s_shared",), "do:a"), R("x_dont", ("s_y_only",), "-do:a", prio=("x_do",))])],
                  REC([E("e1", "s_shared"), E("e2", "s_y_only")]),
                  [("B5 우선 규칙 결론 ACCEPTED, 상대 REJECTED", lambda c: c["B5"].claims.get("-do:a") == "ACCEPTED" and c["B5"].claims.get("do:a") == "REJECTED"),
                   ("B3 는 우선순위를 쓰지 않아 CONFLICT_UNRESOLVED", lambda c: c["B3"].actions.get("do:a") == "CONFLICT_UNRESOLVED")]))
    # 19 출처 있는 예외 규칙(다른 모듈의 결론이 예외를 성립시킴)
    mz = M("Z", "Z", [R("z_state", ("dx:Z",), "state:Z_active", kind="STRICT")])
    mx19 = M("X", "X", [R("x_do", ("s_shared",), "do:a", exc=("state:Z_active",))])
    C.append(Case("C19", "출처 있는 예외 규칙(예외 조건이 다른 모듈 결론)", [mx19, mz], REC([E("e1", "s_shared"), E("d1", "dx:Z", kind="DIAGNOSIS")]),
                  [("B1·B2(모듈 독립)는 예외를 못 봐 권고 유지", lambda c: c["B1"].actions.get("do:a") == "RECOMMENDED"
                    and c["B2"].actions.get("do:a") == "RECOMMENDED"),
                   ("B3·B5(통합)는 예외 성립 → 권고 차단", lambda c: "do:a" not in c["B3"].actions and c["B5"].claims.get("do:a") == "REJECTED"),
                   ("변화 원인 = 접근 범위(ACCESS_SCOPE) — B3 와 B5 동일", lambda c: c["B3"].actions == {k: v for k, v in c["B5"].actions.items() if v == "RECOMMENDED"})],
                  note="exceptions 는 단순 규칙(B3)에서는 INACTIVE, 논증(B5)에서는 undercut 으로 처리되지만 결과는 같다."))
    # 20 지식 변경
    C.append(Case("C20", "의료 지식의 변경(모듈 버전)", [mod_x()], REC([E("e1", "t_lab_neg", kind="LAB"), E("e2", "c_low_pretest")]),
                  [("변경 전 WEAKENED", lambda c: st(c, "B5", "X") == "WEAKENED")], tags=("KNOWLEDGE_CHANGE",)))
    # 21 새 질병 모듈 추가
    C.append(Case("C21", "새로운 질병 모듈 추가", [mod_x(), mod_y()], REC([E("e1", "s_shared")]), [], tags=("MODULE_ADD",)))
    # 22 트리 깊이만 변경
    mw = M("W", "W", [R("w_do", ("s_shared",), "do:a", exc=("state:Z_active",))])
    C.append(Case("C22", "트리 깊이만 변경", [mod_x(), mw, mz], REC([E("e1", "s_shared"), E("d1", "dx:Z", kind="DIAGNOSIS"),
                                                                       E("e2", "t_lab_neg", kind="LAB"), E("e3", "c_low_pretest")]),
                  [], tags=("RELAYOUT",)))
    # 23 입력 순서 변경
    C.append(Case("C23", "그래프 노드·관계 입력 순서 변경", [mod_x(), mod_y(), mx19, mz][:2], REC([E("e1", "s_shared"), E("e2", "t_lab_pos", kind="LAB"),
                                                                                              E("e3", "c_lab_ok"), E("e4", "s_shared", "ABSENT")]),
                  [], tags=("ORDER",)))
    # 24 중복 모듈 입력
    C.append(Case("C24", "중복 질병 모듈 입력", [mod_x(), mod_x()], REC([E("e1", "s_shared")]),
                  [("같은 모듈 두 번 → 한 번만 사용(멱등)", lambda c: c["B5"].decisions.keys() == {"X"} and st(c, "B5", "X") == "SUPPORTED")],
                  tags=("DUPLICATE_MODULE",)))
    # 25 순환 추론 시도
    C.append(Case("C25", "순환 추론 시도", [M("X", "X", [R("x_pq", ("p",), "q", kind="STRICT"), R("x_qp", ("q",), "p", kind="STRICT"),
                                                         R("x_cue", ("q",), "cue:X")])], REC([E("e1", "s_unrelated")]),
                  [("근거 없는 순환은 성립하지 않음", lambda c: c["B3"].rule_evals[("X", "x_cue")].firing != "FIRED"
                    and c["B5"].claims.get("cue:X") != "ACCEPTED"),
                   ("L3 결과를 L1 로 쓰기 거부", lambda c: _raises(lambda: c["rec"].write_inference("cue:X")))]))
    # 26 환자 간 기록 혼입
    C.append(Case("C26", "환자 간 기록 혼입 시도", [mod_x()], REC([E("e1", "s_shared")]),
                  [("다른 환자 사건 → PatientMixError", lambda c: _raises(lambda: REC([E("e1", "s_shared"), E("e9", "s_shared", pid="P2")])))]))
    # 보조: 깊은 반박(깊이 제한 탐색이 놓치는 사례)
    deep = M("X", "X", [R("x_do", ("s_shared",), "do:a"), R("x_m1", ("s_deep",), "m1", kind="STRICT"), R("x_m2", ("m1",), "m2", kind="STRICT"),
                        R("x_m3", ("m2",), "m3", kind="STRICT"), R("x_stop", ("m3",), "-do:a", prio=("x_do",))])
    C.append(Case("C27", "깊은 위치의 중요한 반박 규칙(깊이 제한 비교)", [deep], REC([E("e1", "s_shared"), E("e2", "s_deep")]),
                  [("E 추출은 깊은 반박 보존 → do:a REJECTED", lambda c: c["B5"].claims.get("do:a") == "REJECTED")], tags=("DEEP",)))
    # 보조: H0/H1 가설 출처
    mh = M("X", "X", [R("x_state", ("hyp:X_exac",), "state:X_exac", kind="STRICT"), R("x_expl", ("s_shared",), "expl:X:s_shared", cond=("state:X_exac",)),
                      R("x_dx", ("dx:X",), "rec:X", kind="STRICT")])
    C.append(Case("C28", "H1 실험 부여 가설", [mh], REC([E("d1", "dx:X", kind="DIAGNOSIS"), E("e1", "s_shared"),
                                                        Event("h1", "P1", "hyp:X_exac", "PRESENT", kind="HYPOTHESIS", hyp_origin="EXPERIMENTAL")]),
                  [("판단에 EXPERIMENTAL 출처 표시", lambda c: "EXPERIMENTAL" in c["B5"].decisions["X"].hypothesis_origins)], tags=("HYPOTHESIS",)))
    C.append(Case("C28b", "퇴원 진단을 초기 가설로 쓰지 않음", [mh], REC([E("d1", "dx:X", kind="DIAGNOSIS"), E("e1", "s_shared"),
                                                                     E("fx", "hyp:X_exac", kind="DISCHARGE_DX")]),
                  [("사후 진단 제외", lambda c: "fx" in c["rec"].excluded_after_as_of and c["rec"].fact("hyp:X_exac").value == "UNKNOWN")]))
    return C


def _raises(fn) -> bool:
    try:
        fn()
    except Exception:
        return True
    return False


def shuffled_modules(modules, seed):
    from md04.model import Module
    rnd = random.Random(seed)
    out = []
    for m in modules:
        rs = list(m.rules)
        rnd.shuffle(rs)
        out.append(Module(m.module_id, m.version, m.disease_concept, rs, list(m.constraints), m.sources, m.scope, m.concept_map,
                          m.concept_relations, m.meta, m.synthetic))
    rnd.shuffle(out)
    return out


def shuffled_record(rec, seed):
    rnd = random.Random(seed)
    evs = list(rec.events)
    rnd.shuffle(evs)
    return PatientRecord(rec.patient_id, rec.as_of, tuple(evs))
