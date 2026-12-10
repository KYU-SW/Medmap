"""87회차: 전체 경로(verify_full → public_view) 결과가 설정과 무관하게 같은지 대조용 덤프.
사용: python equiv_pipeline87.py <설정 이름> <출력 json>  — 설정은 환경변수로 이미 지정된 상태에서 실행(이 파일은 기록만).
비교에서 제외하는 필드: exhaustive_check·accuracy(완전 탐색 교차검사 표시 — 요청 경로에서는 끔, 시험에서 따로 확인)."""
import json, os, sys, time
from pathlib import Path
H = Path(__file__).resolve().parents[1]
for p in (H, H / "tests"):
    sys.path.insert(0, str(p))
from jv import pipeline as P
import cases84
from speech import service87 as S

UTTS = ["흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다",
        "NT-proBNP 3500 pg/mL, EF 35%, 양측 하지 부종 있어서 급성 심부전 생각합니다",
        "기침 가래 심해지고 열 38.5도, 흉부 X-ray에서 우하엽 침윤 보여서 폐렴으로 보고 치료하겠습니다",
        "트로포닌 0.5 ng/mL로 상승했고 ST 분절 상승 있어서 STEMI 의심, r/o 대동맥 박리",
        "CT angio에서 분절 폐동맥에 filling defect 보여서 PE로 진단합니다. 심근경색은 아닌 것 같아요",
        "숨이 차고 기좌호흡 있어요. 심부전 의심합니다",
        "COPD 환자인데 호흡곤란 악화, 가래 증가해서 COPD 급성 악화로 생각",
        "CTPA 정상이고 임상 확률 낮아서 폐색전증 배제합니다"]
UPD = [("흉통이랑 호흡곤란 있고 폐색전증 의심합니다", [{"obs_type": "symptom_finding", "b09_code": "OBS:CTPA_RESULT", "name": "CTPA", "polarity": "PRESENT", "value": "NORMAL",
         "observed_at": "2026-12-09T11:00:00+00:00", "available_at": "2026-12-09T11:00:00+00:00", "oid": "N1"}])]


def scrub(x):
    if isinstance(x, dict):
        return {k: scrub(v) for k, v in x.items() if k not in ("exhaustive_check", "accuracy")}
    if isinstance(x, list):
        return [scrub(v) for v in x]
    return x


def main(name, out):
    which = os.environ.get("EQ_SET", "all")
    res, t0 = {}, time.time()
    if which in ("all", "cases"):
        for c in cases84.full_cases():
            res["case:" + c["case"]["case_id"]] = scrub(P.public_view(P.verify_full(c["case"], policy="T2")))
    if which in ("all", "utts"):
        for i, u in enumerate(UTTS):
            case, _ = S.build_case(u, at="2026-12-09T10:00:00+00:00")
            res[f"utt:{i}"] = scrub(P.public_view(P.verify_full(case, policy="T2")))
        for i, (u, new) in enumerate(UPD):
            case, _ = S.build_case(u, at="2026-12-09T10:00:00+00:00")
            res[f"upd:{i}"] = scrub(P.public_view(P.verify_full(case, policy="T2", new_observations=new, review_at="2026-12-09T11:30:00+00:00")))
    json.dump({"config": name, "env": {k: v for k, v in os.environ.items() if k.startswith("MEDMAP_")}, "seconds": time.time() - t0, "results": res},
              open(out, "w"), ensure_ascii=False, sort_keys=True, default=str)
    print(name, len(res), "사례", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
