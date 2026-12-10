"""BASE-05 변이(시험 검증용). 환경변수 B05_MUTATION=<이름> 이면 시험 시작 시 해당 결함을 심는다(코드 파일은 바꾸지 않음 — 실행 중 함수 교체)."""
from __future__ import annotations

import os

import b05paths  # noqa: F401


def _m01():   # 가설 차단을 BASE-04 방식(직접 경로·expl 만)으로 되돌림
    import engine_b04 as E4
    import hyp_guard_b05 as HG

    def g(mods):
        out, rep = E4.separate_hypothesis_states(mods)
        return out, {"tainted_literals": rep["hypothesis_only_states"], "rules_changed": [{"module": m, "rule": r, "conclusion": "", "tainted_inputs": t} for m, r, t in rep["rules_changed"]], "policy": "M01"}
    HG.guard = g


def _m02():   # sev·risk 를 검토 전용으로 취급(차단 안 함)
    import hyp_guard_b05 as HG
    HG.REVIEW_ONLY_PREFIX = HG.REVIEW_ONLY_PREFIX + ("sev:", "risk:")


def _m03():   # 사건 ID 부분 문자열 비교
    import engine_b04 as E4
    class _Sub:                                     # 수정 전 의미: event_id 가 부모 문자열의 '부분'이면 포함
        def __init__(self, ids):
            self.ids = list(ids)

        def __contains__(self, x):
            return any(x in str(i) for i in self.ids)
    E4._exact_ancestors = lambda ids, dp: _Sub(ids)


def _m04():   # 양립 소견에 '확정하지 않음' 제한 누락(양립 = 인과로 표시)
    import dx_review_b05 as DR
    src = DR.contrast

    def c(*a, **k):
        rows = src(*a, **k)
        for x in rows:
            for r in x["relations"]:
                if r["cat"] == "B":
                    r["limit"] = "현재 진단이 이 소견을 설명함"
        return rows
    DR.contrast = c


def _m05():   # 미등록 질환의 소견을 E(미설명)로
    import dx_review_b05 as DR
    src = DR.contrast

    def c(cx, r, deps, concept, a_dis, claim):
        rows = src(cx, r, deps, concept, a_dis, claim)
        if a_dis is None:
            for x in rows:
                if x["category"] == "F":
                    x["category"] = "E"
        return rows
    DR.contrast = c


def _m06():   # 등록 지식 없는 이상 소견을 E 로
    import dx_review_b05 as DR
    DR._other_registrations = lambda cx, deps, e: [{"rule": "FAKE", "disease": "MM:OTHER", "relation": "expl"}]


def _m07():   # 모순 판정에서 미확인(UNCERTAIN·UNKNOWN)을 미충족으로 취급
    import dx_review_b05 as DR
    src = DR._lit_status
    DR._lit_status = lambda r, l: "ABSENT" if src(r, l) != "PRESENT" else "PRESENT"


def _m08():   # 감별 후보 강제(항상 CKD 후보)
    import dx_review_b05 as DR
    src = DR.differentials

    def d(*a, **k):
        x = src(*a, **k)
        if not x["candidates"]:
            x["candidates"] = [{"candidate": "MM:CKD", "status": "CANDIDATE", "why": "강제", "unknown_information": []}]
        return x
    DR.differentials = d


def _m09():   # 이미 확보된 정보도 다시 권고
    import dx_review_b05 as DR
    src = DR.info_needs

    def f(cx, r, deps, concept, a, diff, rows):
        out = src(cx, r, deps, concept, a, diff, rows)
        for x in out["dropped_already_available"]:
            out[x["purpose"]].append({"item": x["item"], "needed_concept": None})
        out["criteria"].append({"item": "UACR 결과 없음", "needed_concept": "RAW:UACR"})
        return out
    DR.info_needs = f


def _m10():   # eGFR '>60' 하한 무시
    import interp_b05 as IB
    IB.egfr_lower_bound = lambda rv, T, lits, au: lits


def _m11():   # 어댑터 원문 보존 제거
    import adapter_lab_b04 as A4
    import adapter_lab_b05 as A5
    A5.convert = A4.convert


def _m12():   # 미래 입력 가설을 비활성 목록에 노출
    import dx_review_b05 as DR
    src = DR.review

    def rv(cx, r, wds, T):
        out = src(cx, r, wds, T)
        out["inactive_hypotheses"] = [h for h in r["assessment"]["physician_hypotheses"] if not h["in_engine_at_T"]]
        return out
    DR.review = rv


def _avail():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent / "avail"))
    import avail_core_b05 as AV
    return AV


def _m13():   # 가용성: RETRO 지표를 ED 24h 로 되돌림
    AV = _avail()
    import inspect
    src = inspect.getsource(AV.subject_stages_v3).replace('idx = [v for v in scr if arrival <= v["t"] <= end]', 'idx = [v for v in scr if arrival <= v["t"] <= T24]')
    ns = dict(AV.__dict__)
    exec(src, ns)
    AV.subject_stages_v3 = ns["subject_stages_v3"]


def _m14():   # 가용성: G 범주 안정 상태 확인 제거
    AV = _avail()
    AV._steady = lambda scr, T: ("ABSENT", "M14")


def _m15():   # 가용성: 틀 A 를 전체 기록으로
    AV = _avail()
    AV._in_frame = lambda v, end: True


def _m16():   # 가용성: 전해질 ALL4 = ANY
    AV = _avail()
    import inspect
    src = inspect.getsource(AV.subject_stages_v3).replace('st["F_ALL4"] = set(cs) <= okc', 'st["F_ALL4"] = bool(okc)')
    ns = dict(AV.__dict__)
    exec(src, ns)
    AV.subject_stages_v3 = ns["subject_stages_v3"]


def _m17():   # 딥스틱 LGE 표기 제거
    import engine_b05 as E5
    import labresult_b04 as LR
    src = E5.use_catalog_b05

    def u():
        cat = src()
        sc = LR._OVERRIDE[-1]["concepts"]["URINE_BLOOD_DIPSTICK"]["scale"]
        sc["LARGE"] = [x for x in sc["LARGE"] if x != "lge"]
        return cat
    E5.use_catalog_b05 = u


def _m18():   # 독립 원본 수 = 발화 규칙 수 + 파생 수(중복 근거 독립 취급)
    import evidence_deps_b05 as ED
    src = ED.Deps.summary_for

    def s(self, c):
        x = src(self, c)
        x["n_independent_origins"] = len(x.get("fired_rules", [])) + len(x.get("derived_and_interpretation", []))
        return x
    ED.Deps.summary_for = s


def _m19():   # 검증기 변이: 자기 지지 위반 검사가 항상 빈 목록
    import evidence_deps_b05 as ED
    ED.Deps.self_support_violations = lambda self: []


def _m20():   # 환자 혼입을 중단하지 않고 다른 환자 항목을 조용히 버림
    import runner_b05 as RN
    import cases_b05 as C
    src = C.build

    def b(case, pk="P1", enc="E1"):
        c = dict(case)
        c["items"] = [x for x in case["items"] if not x.get("patient")]
        return src(c, pk, enc)
    C.build = b
    RN.C = C


MUTATIONS = {f"M{i:02d}": f for i, f in enumerate([_m01, _m02, _m03, _m04, _m05, _m06, _m07, _m08, _m09, _m10, _m11, _m12, _m13, _m14, _m15, _m16, _m17, _m18, _m19, _m20], 1)}
DESCR = {"M01": "가설 차단 직접 경로만(BASE-04 방식)", "M02": "중증도·위험 결론 차단 안 함", "M03": "사건 ID 부분 문자열 비교", "M04": "양립을 인과로 표시",
         "M05": "미등록 질환 소견 → E", "M06": "등록 지식 없는 이상 → E", "M07": "미확인 기준을 미충족으로(거짓 모순)", "M08": "감별 후보 강제",
         "M09": "확보된 정보 재권고", "M10": "eGFR '>60' 하한 무시", "M11": "어댑터 원문 보존 제거", "M12": "미래 가설 목록 노출",
         "M13": "가용성 RETRO 첫 지표만", "M14": "가용성 G 안정 상태 확인 제거", "M15": "가용성 틀 A=전체 기록", "M16": "가용성 전해질 ALL4=ANY",
         "M17": "딥스틱 LGE 표기 제거", "M18": "중복 근거를 독립으로 셈", "M19": "검증기: 자기 지지 검사 항상 통과", "M20": "환자 혼입 조용히 무시"}


def apply():
    m = os.environ.get("B05_MUTATION")
    if m:
        MUTATIONS[m]()
