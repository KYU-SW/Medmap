"""BASE-09 변이 시험 — 일부러 결함을 넣었을 때 시험이 실패하는지(시험 자체 검증). 결과: outputs/mutation_b09.json. 원본 파일은 바꾸지 않는다(실행 중 함수 교체만)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))
import b09paths  # noqa: E402,F401
import finding_interp_b09 as FI  # noqa: E402
import review_b09 as RV  # noqa: E402
import service_b09 as S9  # noqa: E402
import test_b09 as TB  # noqa: E402


def m1(orig):   # 범주 '판정 보류'를 양성으로
    def f(self, fd):
        r = orig(self, fd)
        return ("PRESENT",) + r[1:] if r and r[0] == "UNCERTAIN" else r
    return f


def m2(orig):   # 가용 시각 없으면 채취 시각으로 대체(BASE-08 결함 재도입)
    def f(req):
        req = dict(req, labs=[dict(x, available_at=x.get("available_at") or x["collected_at"]) for x in req.get("labs") or []])
        return orig(req)
    return f


def m3(orig):   # 반박 규칙 무시
    def f(cx, r, p):
        a = orig(cx, r, p)
        if a["refuting_fired"] and a["assessment"].startswith("GUIDELINE"):
            a["assessment"] = "INSUFFICIENT_DATA"
        a["refuting_fired"] = []
        return a
    return f


def m4(orig):   # BASE-10A 판: 같은 검사·같은 시각 충돌을 무시하고 하나라도 이상이면 1건으로 셈(사건 순서·값 선택 결함 재도입)
    def f(self, fd, finds):
        hits = set()
        for sub in fd["of"]:
            sf = finds[sub]
            for e in self.resulted(sf["concept"]):
                if FI._cmp(e.value, sf["op"], sf["value"]):
                    hits.add((sub, e.observed_at))
        if len(hits) >= fd["min"]:
            return ("PRESENT", "MUTANT", ())
        return orig(self, fd, finds)
    return f


def m5(orig):   # 미래 관찰 차단 제거
    def f(req):
        req = dict(req, as_of="2150-03-10T12:00:00+00:00")
        return orig(req)
    return f


def m6(orig):   # 임계 비교 방향 뒤집기
    def f(v, op, x):
        return not orig(v, op, x)
    return f


def m7(orig):   # 기준 미충족을 '정보 부족'으로 뭉개기
    def f(cx, r, p):
        a = orig(cx, r, p)
        if a["assessment"].startswith(("CRITERIA_NOT_MET", "OBSERVED_CRITERIA_NOT_MET")):
            a["assessment"] = "INSUFFICIENT_DATA"
        return a
    return f


def m8(orig):   # BASE-10B: 구별 정보 부족(부분 충족)을 '근거 있음'으로 올림(비특이 증상 단독 경고 결함)
    def f(*a, **k):
        res = orig(*a, **k)
        for v in res.values():
            if v["state"] == "INFO_NEEDED":
                v["state"] = "SUPPORTED"
        return res
    return f


def m9(orig):   # BASE-10B: 과거(회복) AKI 사건을 현재 사건으로 취급(100일 전 AKI 양성 결함 재도입)
    def f(*a, **k):
        d = orig(*a, **k)
        if d["status"].get("DERIVED:AKI_PAST_EPISODE_NOT_CURRENT") == "PRESENT":
            d["status"]["DERIVED:AKI_CURRENT_OR_RECENT"] = "PRESENT"
        return d
    return f


import suspicion_b10b as Q  # noqa: E402

MUTS = [("M1_UNCERTAIN_AS_PRESENT", FI.Interp, "OBS_CATEGORY", m1), ("M2_AVAILABLE_AT_BACKFILL", S9, "to_case", m2), ("M3_IGNORE_REFUTING", RV, "assess_pack", m3),
        ("M4_COUNT_SAME_TIME", FI.Interp, "COUNT_DISTINCT", m4), ("M5_FUTURE_LEAK", S9, "to_case", m5), ("M6_THRESHOLD_FLIP", FI, "_cmp", m6),
        ("M7_NOT_MET_AS_INSUFFICIENT", RV, "assess_pack", m7), ("M8_PARTIAL_AS_SUPPORTED", Q, "evaluate", m8), ("M9_PAST_AKI_AS_CURRENT", Q, "derived", m9)]


def run_suite():
    TB._OUT.clear()
    suite = unittest.TestSuite()
    for cls in (TB.TestCases, TB.TestFlow):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    try:                                                    # BASE-10A: 해석기 이중 방어 시험(같은 시각 충돌) 포함
        import test_b10a as T10
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(T10.TestInterpreterDefenseInDepth))
    except ImportError:
        pass
    try:                                                    # BASE-10B: 의심 질환 검토 시험 포함
        import test_b10b as T10B
        for cls in (T10B.TestSuspicionStates, T10B.TestSuspicionPolicy):
            suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    except ImportError:
        pass
    res = unittest.TextTestRunner(stream=open("/dev/null", "w"), verbosity=0).run(suite)
    return res.testsRun, [str(t[0]).split()[0] for t in res.failures + res.errors]


def main():
    n0, f0 = run_suite()
    out = {"baseline": {"tests": n0, "failed": f0}, "mutations": []}
    for name, obj, attr, mk in MUTS:
        orig = getattr(obj, attr)
        setattr(obj, attr, mk(orig))
        try:
            n, failed = run_suite()
        finally:
            setattr(obj, attr, orig)
        out["mutations"].append({"mutation": name, "killed": bool(failed), "failed_tests": failed})
        print(name, "KILLED" if failed else "SURVIVED", failed[:6])
    out["killed"] = sum(m["killed"] for m in out["mutations"])
    out["total"] = len(MUTS)
    (HERE / "outputs" / "mutation_b09.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("baseline", n0, f0, "killed", out["killed"], "/", out["total"])
    if f0 or out["killed"] < out["total"]:              # BASE-10B: 기준 시험 실패·살아남은 변이 → 종료 코드 1(시험 실패가 정상 종료로 전달되지 않게)
        sys.exit(1)


if __name__ == "__main__":
    main()
