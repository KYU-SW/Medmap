"""공개 데모 종단 시험: 발화 → 지침 기준 판정 → 안전 항목. 기대값은 지침 규칙(ESC PE 2019·ESC HF 2021)에서 직접 나온 것."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from medmap_demo.speech import public_demo87 as D  # noqa: E402


def test_pe_criteria_met_with_ctpa_and_probability():
    r = D.run("CT angio에서 분절 폐동맥에 filling defect 보이고 임상 확률 중간이라 폐색전증 진단합니다")
    assert r["status"] == "OK" and r["review"]["criteria"]["state"] == "MET"


def test_pe_suspected_is_undetermined_and_lists_missing():
    r = D.run("흉통이랑 호흡곤란 있고 디다이머 양성이라 폐색전증 의심합니다")
    c = r["review"]["criteria"]
    assert c["state"] == "UNDETERMINED" and c["satisfied_or_missing_paths"]
    assert any(d["candidate"] == "MM:MYOCARDIAL_INFARCTION" for d in r["review"]["differential"])


def test_safety_high_probability_negative_ddimer():
    r = D.run("임상 확률 높은데 디다이머 음성이라 폐색전증 배제하려고 합니다")
    assert r["understood"]["judgments"][0][1] == "배제"
    assert r["review"]["safety"], "ESC III A: 높은 임상 확률에서 D-dimer 음성으로 배제하지 않음 경고가 나와야 함"


def test_acute_hf_criteria_met():
    r = D.run("NT-proBNP 3500 pg/mL, EF 35%, 기좌호흡 있어서 급성 심부전 생각합니다")
    assert r["review"]["criteria"]["state"] == "MET"


def test_no_judgment():
    assert D.run("기침하고 열이 나요")["status"] == "NO_JUDGMENT_IN_UTTERANCE"


def test_speed_under_one_second():
    D.run("흉통 있고 폐색전증 의심")   # 예열
    r = D.run("기좌호흡이랑 야간 호흡곤란 있고 BNP 850으로 심부전 생각합니다")
    assert r["ms"] < 1000


def test_pneumonia_doctor_cited_symptoms_meet_criteria():
    # 88회차: 지침(B09-CAP19)이 증상 목록을 정하지 않음 → 의사가 폐렴 판단과 함께 말한 호흡기 증상·발열 = 의사 기록 증상·징후
    r = D.run("기침 가래 심해지고 열 삼십팔 점 오 도, 흉부 X-ray에서 우하엽 침윤 보여서 폐렴으로 보고 치료하겠습니다")
    assert r["review"]["criteria"]["state"] == "MET"


def test_pneumonia_symptoms_not_derived_without_pneumonia_judgment():
    from medmap_demo.speech import parse87 as P
    out = P.parse("기침이랑 가래 늘어서 COPD 악화로 생각합니다", at="2026-12-09T10:00:00+00:00")
    assert not any(o.get("b09_code") == "MM:PNEUMONIA_SYMPTOMS_SIGNS_DOCUMENTED" for o in out["observations"])


def test_derived_rules_are_data_driven_and_connected():
    """일반화(88회차): 파생 규칙은 knowledge/derived_documentation.yaml 에만 있고, 각 규칙은 출처를 갖고 실제 지식 묶음 기준 조건과 연결된다."""
    import yaml
    know = Path(__file__).resolve().parents[1] / "medmap_demo" / "knowledge"
    rules = yaml.safe_load((know / "derived_documentation.yaml").read_text(encoding="utf-8"))["rules"]
    used = set()
    for f in (know / "diseases").glob("*.yaml"):
        pk = yaml.safe_load(f.read_text(encoding="utf-8"))
        for v in (pk.get("findings") or {}).values():
            used |= set(v.get("of") or []) | ({v["code"]} if v.get("code") else set())
        for grp in ("criteria", "refuting", "severity", "safety"):   # 89회차: 경로에 직접 쓰인 조건 이름도 연결로 인정(예: 중증도 규칙의 rome_moderate_criteria_met)
            for c in pk.get(grp) or []:
                used |= {x.lstrip("-") for x in c.get("all_of") or []}
    for r in rules:
        assert r["source"].get("id"), r["id"]
        assert r["derive"] in used, f"{r['id']}: {r['derive']} 를 쓰는 기준 조건이 지식 묶음에 없음"
        assert not set(r.get("exclude") or []) & set(r.get("from") or {}), r["id"]


def _wells(u):
    from medmap_demo.speech import parse87 as P
    return [o for o in P.parse(u, at="2026-01-01T10:00:00")["observations"] if o.get("oid") == "DERIVED:PE_WELLS_TWO_LEVEL"]


def test_wells_likely_from_findings_triggers_safety():
    """88회차: 2단계 Wells(점수형 파생 규칙) — 맥박 115(1.5)+최근 수술(1.5)+DVT 병력(1.5)=하한 4.5 > 4 → PE-likely → D-dimer 음성 배제 경고."""
    u = "맥박 115, 최근 수술, DVT 병력 있는데 디다이머 음성이라 폐색전증 배제하려고 합니다"
    w = _wells(u)
    assert w and w[0]["value"] == "LIKELY" and w[0]["derived"]["score_range"][0] == 4.5
    assert D.run(u)["review"]["safety"]


def test_wells_unknown_items_do_not_make_unlikely():
    """모르는 항목이 남아 점수 상한이 4를 넘으면 PE-unlikely 를 만들지 않는다(없는 값을 만들지 않음)."""
    assert _wells("맥박 80이고 폐색전증 의심합니다") == []


def test_explicit_probability_overrides_wells():
    w = _wells("임상 확률 낮은데 맥박 115, 최근 수술, DVT 병력 있어서 폐색전증 의심합니다")
    assert w == []   # 의사가 말한 확률이 있으면 파생하지 않음
