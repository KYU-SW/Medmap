"""격리 탐색: v4 PE 추론기(무수정)가 검사 전 확률 상황 A~H 와 혈역학 상황에서 CTPA 음성·양성, D-dimer 정상에 내는 원시 판단을 기록한다.
새 방향 관계를 만들지 않는다. 출력은 '현재 코드 동작'이며 의학적 정답이 아니다.
결과 knowledge/v5_2b_p0_pe_code_behavior.json."""
import json
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H.parent / "hybrid_reassessment_v5_2a2"))
import hybrid522  # noqa: E402,F401  (경로 설정)
from hybrid4 import graphs as GR, reason as RS4  # noqa: E402
from hybrid4.graphs import Doc, Episode, Hypothesis  # noqa: E402

PE = "DX:Pulmonary embolism"
NEG = "IMPRESSION: No evidence of pulmonary embolism."
POS = "IMPRESSION: Acute pulmonary embolism in the right lower lobe segmental arteries."
DD = "D-dimer measured by ELISA was normal, below the age-adjusted cut-off."
SUS = "Pulmonary embolism is suspected."
STABLE = " The patient is hemodynamically stable."
RS = {"graph": RS4.Reasoner(GR.normalized_relations(), "graph")}


def pre(level, tool="the Wells score"):
    return f"Clinical probability was assessed as {level} using {tool}."


SCEN = {
    "A_LOW": [("n1", SUS + " " + pre("low") + STABLE, 1.0, None)],
    "B_INTERMEDIATE": [("n1", SUS + " " + pre("intermediate") + STABLE, 1.0, None)],
    "C_HIGH": [("n1", SUS + " " + pre("high") + STABLE, 1.0, None)],
    "D_NOT_RECORDED": [("n1", SUS + STABLE, 1.0, None)],
    "E_LOW_HIGH_SAME_TIME": [("n1", SUS + " " + pre("low") + STABLE, 1.0, None), ("n2", pre("high"), 1.0, None)],
    "F_CHANGED_OVER_TIME": [("n1", SUS + " " + pre("low") + STABLE, 1.0, None), ("n2", pre("high"), 3.0, None)],
    "G_OTHER_EPISODE_HIGH": [("n1", SUS + " " + pre("low") + STABLE, 1.0, "E2"), ("n0", pre("high"), 0.2, "E0")],
    "H_DIFFERENT_TOOLS": [("n1", SUS + " " + pre("low", "the revised Geneva score") + STABLE, 1.0, None), ("n2", pre("intermediate", "the Wells score"), 1.0, None)],
    "S1_STABILITY_NOT_RECORDED_LOW": [("n1", SUS + " " + pre("low"), 1.0, None)],
    "S2_UNSTABLE_LOW": [("n1", SUS + " " + pre("low") + " The patient is hemodynamically unstable.", 1.0, None)],
    "T1_TWO_LEVEL_UNLIKELY": [("n1", SUS + " PE was considered unlikely according to the Wells score." + STABLE, 1.0, None)],
}
TESTS = {"CTPA_NEGATIVE": ("r1", NEG, "CTPA_REPORT"), "CTPA_POSITIVE": ("r1", POS, "CTPA_REPORT"), "DDIMER_NORMAL": ("l1", DD, "LAB")}


def run(scen, test):
    eps = {"E2", "E0"} if scen.startswith("G_") else {"E1"}
    pg = GR.PatientGraph("SYN-PROBE")
    for e in sorted(eps):
        pg.add_episode(Episode(e, "PAST_EPISODE" if e == "E0" else "CURRENT_EVALUATION"))
    cur = "E2" if "E2" in eps else "E1"
    pg.add_hypothesis(Hypothesis("h_pe", "Pulmonary embolism", PE, 0.0, episode_id=cur), True)
    for rid, txt, t, ep in SCEN[scen]:
        pg.add_record(Doc(rid, txt, "NOTE", t, t), ep or (cur if len(eps) > 1 else None))
    rid, txt, typ = TESTS[test]
    pg.add_record(Doc(rid, txt, typ, 4.0, 5.0), cur if len(eps) > 1 else None)
    r = RS["graph"].evaluate(pg, 6.0)
    h = next(x for x in r["hypotheses"] if x["hyp_id"] == "h_pe")
    items = [i for i in h["items"] if i.get("relation_id") and i["source_record_id"] == rid]
    return {"context": {k: {"status": v["status"], "values": v["values"], "sources": v["sources"]} for k, v in h["context"].items()},
            "judgments": [{"relation_id": i["relation_id"], "direction": i["direction"], "stage": i.get("stage"), "hold_reason": i["hold_reason"],
                           "missing": i["decision"]["missing"] if i.get("decision") else [], "conflicts": i["decision"]["conflicts"] if i.get("decision") else []}
                          for i in items]}


def main():
    out = {"note": "v4 추론기(무수정) 현재 동작 기록. 의학 정답 아님. 신규 방향 관계 0.", "scenarios": {k: [x[1] for x in v] for k, v in SCEN.items()}, "results": {}}
    for s in SCEN:
        out["results"][s] = {t: run(s, t) for t in TESTS}
    p = H / "knowledge" / "v5_2b_p0_pe_code_behavior.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for s, d in out["results"].items():
        print(s, {t: [(j["relation_id"], j["direction"], j["stage"]) for j in v["judgments"]] for t, v in d.items()},
              "pretest=", d["CTPA_NEGATIVE"]["context"]["pretest"]["status"], d["CTPA_NEGATIVE"]["context"]["pretest"]["values"],
              "haemo=", d["CTPA_NEGATIVE"]["context"]["haemodynamic_instability"]["status"])


if __name__ == "__main__":
    main()
