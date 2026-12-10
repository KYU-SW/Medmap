"""89회차 통합 어휘·역할 관계 빌드 시험(입력 파일 읽기 전용, 출력은 tmp)."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


def _build(tmp_path):
    subprocess.run([sys.executable, "-I", str(HERE / "tools/build_vocab89.py"), "--out", str(tmp_path)], check=True, capture_output=True)
    return {k: json.loads((tmp_path / f"{k}89.json").read_text(encoding="utf-8")) for k in ("vocab", "relations", "coverage")}


def test_build(tmp_path):
    r = _build(tmp_path)
    v, rel, cov = r["vocab"], r["relations"]["relations"], r["coverage"]
    assert cov["problems"] == []
    assert cov["friend_app_names"]["unmapped"] == [] and cov["friend_app_names"]["total"] == 105
    # 88회차 결함: '숨이 참' → 호흡곤란 → 엔진 코드
    cid = v["alias"]["숨이참"]
    assert cid == "SX:DYSPNEA" and v["concepts"][cid]["engine"] == "MM:CC_DYSPNEA"
    # 엔진 코드는 모두 엔진 관찰 목록 안
    support = json.loads((HERE / "outputs/engine_support_snapshot.json").read_text(encoding="utf-8"))
    eng = {o["code"] for d in support["observations_by_disease"].values() for o in d["observations"]}
    assert all(c["engine"] in eng for c in v["concepts"].values() if c["engine"])
    # DDXPlus·HPO 관계는 역할 관계만(진단 기준 역할을 만들지 않음)
    roles = {(x["source"], x["role"]) for x in rel}
    assert all(role in ("MAY_PRESENT", "RISK_FACTOR") for s, role in roles if s in ("DDXPlus", "HPO"))
    # 판단 지식 기준 관찰은 엔진 지식에서만 온다
    assert all(x["source"].startswith("진료 지침") and x.get("guideline") for x in rel if x["role"] in ("CRITERION_FINDING", "GUIDELINE_COMPATIBLE", "GUIDELINE_RISK"))
    # 진단 기준 관찰은 지침 진단 기준 논리식에 실제로 있는 것만 — PE 기준(CTPA·임상 확률·V/Q)에 호흡곤란은 없다
    assert not any(x["mm"] == "MM:PE" and x["role"] == "CRITERION_FINDING" and x["concept"] == "SX:DYSPNEA" for x in rel)
    assert any(x["mm"] == "MM:PE" and x["role"] == "GUIDELINE_COMPATIBLE" and x["concept"] == "SX:DYSPNEA" for x in rel)
    # 확률·가중치 필드 없음
    assert not any(k in x for x in rel for k in ("prob", "probability", "weight", "score"))
    pe = [x for x in rel if x["mm"] == "MM:PE" and x["source"] == "DDXPlus"]
    assert {x["concept"] for x in pe} >= {"SX:DYSPNEA", "SX:HEMOPTYSIS", "RF:VTE_HISTORY"}
