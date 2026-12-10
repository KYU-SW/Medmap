"""b19fr 엔진 사본·평가 스크립트 필수 시험(프롬프트 11절 18항). 엔진 사본만 import(원본 base19_engine 경로 금지).
실행: cd exp/b19_final_repair_20261206 && ~/ai_env/bin/python -m pytest -q tests/test_b19fr.py"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

A = Path(__file__).resolve().parents[1]
EXP = A.parent
ENG = EXP / "b19fr_engine_20261206"
for p in (str(ENG), str(ENG / "extract"), str(EXP / "base17_eval" / "tools"), str(A / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)
import engine_b19 as EN  # noqa: E402
import knowledge_b19 as K  # noqa: E402

assert Path(EN.__file__).resolve().parent == ENG
SYMPTOMS, PAIN, LESION, CHEST_PAIN, FEVER = "CUI_REDACTED", "CUI_REDACTED", "CUI_REDACTED", "CUI_REDACTED", "CUI_REDACTED"


@pytest.fixture(scope="module")
def eng():
    return EN.MedMapEngine(cand_limit=60, use_prior=True)


def _st(present, absent=(), labs=None):
    return {"present": {f: f"e{i}" for i, f in enumerate(present)}, "absent": {f: f"a{i}" for i, f in enumerate(absent)}, "uncertain": {},
            "dx_mentions": {}, "drugs": set(), "labs": labs or {}, "history": set(), "labq": {}}


def _cands(eng, st, monkeypatch, generic):
    monkeypatch.setattr(EN, "FR_GENERIC", generic)
    return eng.candidates(st, [], EN.Trace())


# 1·2·3 일반어 씨앗 제외 / 구체 증상 보존 / Pain·Lesion 보존
def test_01_symptoms_not_seed(eng, monkeypatch):
    st = _st([SYMPTOMS, CHEST_PAIN])
    routes_on, why_on = _cands(eng, st, monkeypatch, True)
    assert st["fr_seed_excluded"] == [SYMPTOMS]
    assert SYMPTOMS in st["present"]                       # 근거 기록 유지
    assert not any(f == SYMPTOMS for v in why_on.values() for f, *_ in v)


def test_02_specific_symptom_preserved(eng, monkeypatch):
    r_off, _ = _cands(eng, _st([CHEST_PAIN]), monkeypatch, False)
    r_on, _ = _cands(eng, _st([CHEST_PAIN]), monkeypatch, True)
    assert set(r_off) == set(r_on) and len(r_on) > 0


def test_03_pain_lesion_not_deleted(eng, monkeypatch):
    for f in (PAIN, LESION):
        r_on, _ = _cands(eng, _st([f]), monkeypatch, True)
        assert len(r_on) > 0, f
    assert PAIN not in EN.GENERIC_SEEDS and LESION not in EN.GENERIC_SEEDS


# 4 계층 경로 기록
def test_04_hier_route_recorded():
    import s8_fr as S
    assert "HIER" in S.route_class("D1", {"D1": {"A_FINDING"}}, {"D1": [("F", "PHENO", "HIER")]})
    assert S.route_class("D1", {"D1": {"A_FINDING"}}, {"D1": [("F", "PHENO", "EXACT")]}) == ["DIRECT"]


# 5·6 문헌 후보 보존 / 문헌만으로 지지 없음
def test_05_lit_candidates_kept(eng, monkeypatch):
    r_on, _ = _cands(eng, _st([FEVER]), monkeypatch, True)
    assert any("K_LIT" in v for v in r_on.values())


def test_06_lit_gives_no_support():
    assert EN._support_grade([{"kind": "LIT", "lo": None, "hi": None}], "EXACT") == 0
    assert EN.ORD["LIT"] == 0


class _FakeLab:
    def __init__(self, pd, pa):
        self.pd, self.pa = pd, pa

    def p(self, cohort, d, g, state):
        return self.pd

    def p_all(self, cohort, g, state):
        return self.pa

    def diseases_for_q(self, *a, **k):
        return []


# 7·8 수치 근거 방향 / 미시행 대 정상
def test_07_numeric_direction(eng, monkeypatch):
    monkeypatch.setattr(EN, "FR_LABDIR", True)
    monkeypatch.setattr(eng, "lablik", _FakeLab(0.6, 0.2))
    st = _st([], labs={"LG1": ("ABNORMAL_HIGH", 9.9, "u", "e1")})
    st["present_all"] = {}
    c = eng.compare("CUI_REDACTED", st)
    assert c["lab_dir"] == {"LG1:ABNORMAL_HIGH": pytest.approx(3.0)}
    assert not c["support"]                               # 수치는 서열 지지로 자동 승격되지 않음
    monkeypatch.setattr(eng, "lablik", _FakeLab(0.1, 0.2))
    assert eng.compare("CUI_REDACTED", st)["lab_dir"]["LG1:ABNORMAL_HIGH"] < 1.0


def test_08_not_performed_vs_normal(eng, monkeypatch):
    monkeypatch.setattr(EN, "FR_LABDIR", True)
    monkeypatch.setattr(eng, "lablik", _FakeLab(0.6, 0.2))
    st = _st([])
    st["present_all"] = {}
    c0 = eng.compare("CUI_REDACTED", st)                      # 검사 없음
    assert not any(k.startswith("LAB:") for k in c0["numeric"])
    st2 = _st([], labs={"LG1": ("NORMAL", 1.0, "u", "e1")})
    st2["present_all"] = {}
    c1 = eng.compare("CUI_REDACTED", st2)                     # 측정된 정상
    assert "LAB:LG1:NORMAL" in c1["numeric"] and c1["lab_dir"] == {}


class _FakeCC:
    def p(self, cohort, d, f):
        return (0.5, 5.0, 50)

    def diseases_for(self, cohort, f, **k):
        return ["CUI_REDACTED"]


# 9 주호소 통계는 주호소로 지정된 소견에만
def test_09_cc_only_chief(eng, monkeypatch):
    monkeypatch.setattr(eng, "cclik", _FakeCC())
    monkeypatch.setattr(EN, "FR_CC_CHIEF", True)
    st = _st([CHEST_PAIN])
    st["present_all"] = dict(st["present"])
    st["chief_complaint"] = set()
    c = eng.compare("CUI_REDACTED", st)
    assert not any(k.startswith("CC:") for k in c["numeric"]) and not any(m == "DATA_CC" for _f, _g, m, _e in c["support"])
    st["chief_complaint"] = {CHEST_PAIN}
    assert "CC:" + CHEST_PAIN in eng.compare("CUI_REDACTED", st)["numeric"]
    monkeypatch.setattr(EN, "FR_CC_CHIEF", False)
    st.pop("chief_complaint")
    assert "CC:" + CHEST_PAIN in eng.compare("CUI_REDACTED", st)["numeric"]   # 기본(원본) 동작 보존


# 10 진료 환경 불명(ADD-2 구현 제외 — 현재 동작 고정 기록: INPT 이식 표시)
def test_10_unknown_setting_marked_transported(eng):
    eng.prepare({"case_id": "t", "documents": [{"text": "chest pain"}], "setting": "INPT"})
    assert eng.stats_note["transported"] is True and eng.stats_note["lab_cohort"].startswith("MIMIC4_INPT")


# 11·12 as_of
def test_11_invalid_as_of_raises(eng, monkeypatch):
    monkeypatch.setattr(EN, "FR_ASOF_STRICT", True)
    for bad in ("not-a-date", "2026-01-01T00:00:00", ""):
        with pytest.raises(ValueError):
            eng.prepare({"case_id": "t", "documents": [{"text": "fever"}], "as_of": bad})


def test_12_null_as_of_explicit(eng, monkeypatch):
    monkeypatch.setattr(EN, "FR_ASOF_STRICT", True)
    P = eng.prepare({"case_id": "t", "documents": [{"text": "fever"}], "as_of": None})
    assert P["time_status"] == "NO_AS_OF"
    assert any(s["module"] == "temporal" and "NO_AS_OF" in s["note"] for s in P["tr"].steps)


# 13 집합 순서 무관(해시 시드 2개, 별도 프로세스)
def _dwf(seed, det):
    code = ("import sys;sys.path.insert(0,%r);import knowledge_b19 as K;import json;"
            "print(json.dumps(sorted(set(d for d,_,_ in K.diseases_with_finding('%s')))))") % (str(ENG), PAIN)
    env = dict(os.environ, PYTHONHASHSEED=str(seed), B19FR_DETERM="1" if det else "0")
    return json.loads(subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout)


def test_13_deterministic_search():
    assert _dwf(1, True) == _dwf(2, True)


# 14 추적 ON/OFF 동일(전체 실행 결과로 확인)
def test_14_trace_invariance_from_run():
    f = A / "outputs" / "T1_trace" / "rows.jsonl"
    if not f.exists():
        pytest.skip("T1_trace 실행 결과 없음")
    n = 0
    for l in open(f):
        r = json.loads(l)
        if "error" in r:
            continue
        on = {k: v for k, v in r["BASE_T_sig"].items() if k != "full_order"}
        assert r["BASE_sig"] == on, r["id"]
        assert r["BASE_comp_rank"] == r["BASE_T_comp_rank"] and r["BASE_review"] == r["BASE_T_review"] and r["BASE_alert_new"] == r["BASE_T_alert_new"]
        n += 1
    assert n == 535


# 15 실행 오류 → 비0 종료
def test_15_error_returns_nonzero(tmp_path):
    out = f"pytest_fail_{os.getpid()}"
    env = dict(os.environ, B19FR_OUT=out, B19FR_SET="base", B19FR_LIMIT="2", B19FR_TEST_FAIL_N="1")
    rc = subprocess.run([sys.executable, "-I", str(A / "tools" / "s8_fr.py"), "1"], env=env, capture_output=True, text=True).returncode
    comp = json.loads((A / "outputs" / out / "completeness.json").read_text())
    assert rc == 3 and comp["complete"] is False and comp["errors"] == 1


# 16·17·18 추가 질환 시제품
def test_16_17_addl_lists_keep_doctor_and_shared():
    import s8_fr as S
    comp = {"H": {"support": [("f1", 3, "EXACT", "e")]}, "A": {"support": [("f1", 3, "EXACT", "e")]}, "B": {"support": [("f2", 3, "EXACT", "e")]}}
    full = ["H", "A", "B"]
    la, lb, lc, U = S.build_addl_lists(full, comp, {"H"}, "H", {"f1": "e", "f2": "e"}, lambda x: "finding")
    assert la == ["A", "B"]                 # 독립 탐색: 공유 소견(f1)으로 지지되는 A 유지
    assert lb == ["B"] and U == {"f2"}      # 보완 탐색: 설명 안 되는 소견
    assert "H" in full                      # 의사 판단은 순위에서 제거되지 않음(시제품은 별도 목록)
    assert set(lc) == {"A", "B"}


def test_18_unrecorded_not_negative(eng):
    st = _st([CHEST_PAIN])
    st["present_all"] = dict(st["present"])
    c = eng.compare("CUI_REDACTED", st)
    assert not any(k.startswith("NOT:") for k in c["numeric"])
    assert not any(w in ("STRONG_PHENO_ABSENT",) for _f, w, _e in c["oppose"])
