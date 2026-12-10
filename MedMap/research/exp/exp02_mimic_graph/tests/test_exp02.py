"""EXP-02 최소 검증(가상 입력만 — 실제 MIMIC 행 없음).

V1 환자·방문 연결: ECG 는 같은 subject 만, 체류 시간창 밖 검사·영상 제외
V2 검사 결과와 시점: observed=charttime, recorded=storetime, storetime 없으면 미사용
V3 미래 정보 누출 없음: 퇴실 후 결과는 각 시점 추론에 영향 없음(전체 기록부 재계산 = 증분)
V4 의료 개념 연결: 임계치·참고범위·키워드·ECG 문구·영상 부정어
V5 미검사 ≠ 음성: 측정 없음·언급 없음 = 레코드 없음, 결과 대기 = 음성 아님
V6 시간순 갱신: T0→T1→T2 경로 전이 기록, 증분 = 전체 재계산
V7 NOT_SATISFIED ≠ 질환 배제: 규칙 불충족이어도 질환 노드·출력 유지
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import mimic_adapter as A  # noqa: E402
from cohort import match_disease  # noqa: E402
from graph_engine import PatientRecord, ReasoningSession, Status, infer  # noqa: E402
from knowledge_real_kg import build_real_graph  # noqa: E402
from report_ko import to_json  # noqa: E402
import run_timeline as R  # noqa: E402

G, _ = build_real_graph(extra_hp_nodes=A.EXTRA_HP_NODES, discriminators=True)
IN = pd.Timestamp("2150-01-01 10:00")
OUT = pd.Timestamp("2150-01-01 18:00")
T0 = A.ts(IN)


def tstr(h):
    return str(IN + pd.Timedelta(hours=h))


def virtual_stay(**kw):
    st = {"stay_id": 1, "subject_id": 100, "hadm_id": 500.0, "intime": IN, "outtime": OUT, "gender": "F",
          "temperature": 98.6, "heartrate": 112, "resprate": 18, "o2sat": 97, "sbp": 120, "dbp": 70,
          "chiefcomplaint": "Chest pain, SOB"}
    st.update(kw)
    return st


LAB_COLS = ["labevent_id", "subject_id", "hadm_id", "specimen_id", "itemid", "charttime", "storetime", "value",
            "valuenum", "valueuom", "ref_range_lower", "ref_range_upper", "flag", "priority"]


def labs_df(rows):
    return pd.DataFrame([dict(zip(LAB_COLS, r)) for r in rows], columns=LAB_COLS)


ECG_COLS = ["study_id", "subject_id_ext", "ecg_time_ext", "ed_stay_id", "subject_id_mm", "ecg_time_mm"] + \
    [f"report_{i}" for i in range(18)]


def ecg_df(rows):
    out = []
    for study, subj, h, stmts in rows:
        d = {"study_id": study, "subject_id_ext": subj, "ecg_time_ext": tstr(h), "ed_stay_id": 1, "subject_id_mm": subj,
             "ecg_time_mm": tstr(h)}
        for i in range(18):
            d[f"report_{i}"] = stmts[i] if i < len(stmts) else None
        out.append(d)
    return pd.DataFrame(out, columns=ECG_COLS)


RAD_COLS = ["note_id", "subject_id", "hadm_id", "note_type", "note_seq", "charttime", "storetime", "text", "exam_name"]


def rad_df(rows):
    return pd.DataFrame([{"note_id": n, "subject_id": 100, "hadm_id": 500.0, "note_type": "RR", "note_seq": 1,
                          "charttime": tstr(c), "storetime": (tstr(s) if s is not None else None), "text": t,
                          "exam_name": e} for n, c, s, t, e in rows], columns=RAD_COLS)


CTA_POS = ("EXAMINATION: CTA CHEST\nINDICATION: eval for PE\nTECHNIQUE: PE protocol\n"
           "FINDINGS: Filling defects in the right lower lobe segmental arteries. No pericardial effusion.\n"
           "IMPRESSION: Acute pulmonary embolism.")
CTA_NEG = ("EXAMINATION: CTA CHEST\nINDICATION: r/o PE\nFINDINGS: No filling defect. Small pericardial effusion.\n"
           "IMPRESSION: No pulmonary embolism.")


class T(unittest.TestCase):
    def test_v4_triage_thresholds_and_keywords(self):
        recs = {r.node_id: r for r in A.triage_records("p", virtual_stay(), T0)}
        self.assertEqual(recs["HP:0001649"].status, Status.POSITIVE)          # 112 > 100
        self.assertEqual(recs["HP:0001945"].status, Status.NEGATIVE)          # 98.6°F
        self.assertEqual(recs["HP:0100749"].status, Status.POSITIVE)          # chest pain
        self.assertEqual(recs["HP:0002094"].status, Status.POSITIVE)          # SOB
        self.assertNotIn("HP:0012735", recs)                                  # 기침 언급 없음 → 레코드 없음(미기록)
        self.assertEqual(recs["HP:0001649"].unit, "bpm")
        self.assertEqual(recs["HP:0001649"].recorded_at, T0)

    def test_v4_celsius_like_value_is_uncertain_not_converted(self):
        recs = {r.node_id: r for r in A.triage_records("p", virtual_stay(temperature=38.5), T0)}
        self.assertEqual(recs["HP:0001945"].status, Status.UNCERTAIN)

    def test_v5_missing_vital_not_recorded(self):
        recs = {r.node_id for r in A.triage_records("p", virtual_stay(o2sat=float("nan"), sbp=None), T0)}
        self.assertNotIn("HP:0012418", recs)
        self.assertNotIn("HP:0002615", recs)

    def test_fever_reported_vs_measured_positive_wins(self):
        pr = PatientRecord("p")
        for r in A.triage_records("p", virtual_stay(chiefcomplaint="fever, cough"), T0):
            pr.add(r)
        self.assertEqual(pr.view(T0)["HP:0001945"].status, Status.POSITIVE)

    def test_cc_negated_not_positive(self):
        recs = {r.node_id for r in A.triage_records("p", virtual_stay(chiefcomplaint="fall, no chest pain"), T0)}
        self.assertNotIn("HP:0100749", recs)

    def test_v4_lab_status(self):
        self.assertEqual(A.lab_status("0.05", 0.05, 0.01)[0], Status.POSITIVE)
        self.assertEqual(A.lab_status("<0.01", None, 0.01)[0], Status.NEGATIVE)
        self.assertEqual(A.lab_status("0.005", 0.005, 0.01)[0], Status.NEGATIVE)
        self.assertEqual(A.lab_status("HEMOLYZED", None, 0.01)[0], Status.UNCERTAIN)
        self.assertEqual(A.lab_status("0.5", 0.5, None)[0], Status.UNCERTAIN)       # 참고범위 없음 → 판정 안 함
        self.assertEqual(A.lab_status(None, None, 0.01, "<0.01.  cTropnT > 0.10 ng/mL suggests Acute MI.")[0], Status.NEGATIVE)
        self.assertEqual(A.lab_status(float("nan"), None, 5.0, "GREATER THAN 300.  LOW RISK")[0], Status.POSITIVE)
        self.assertEqual(A.lab_status(None, None, 0.01, "___")[0], Status.UNCERTAIN)          # 가린 값 → 판정 안 함
        self.assertEqual(A.lab_status(None, None, 500, "As of ___ see Chemistry for D-Dimer results.")[0], Status.UNCERTAIN)
        self.assertEqual(A.lab_status(None, None, None, "<0.01.")[0], Status.UNCERTAIN)      # 참고범위 없으면 해석 안 함
        self.assertEqual(A.lab_status("0.02", 0.02, 0.01, "<0.01.")[0], Status.POSITIVE)     # 수치가 있으면 수치 우선
        self.assertEqual(A.hiv_status("screen", "REACTIVE"), Status.UNCERTAIN)      # 선별 반응성은 확진 아님
        self.assertEqual(A.hiv_status("confirm", "POSITIVE"), Status.POSITIVE)
        self.assertEqual(A.hiv_status("screen", "NEGATIVE"), Status.NEGATIVE)

    def test_v2_v5_lab_time_semantics(self):
        rows = [
            {"labevent_id": 1, "itemid": 51003, "charttime": T0 + 1800, "storetime": T0 + 5400, "value": "0.08",
             "valuenum": 0.08, "valueuom": "ng/mL", "ref_range_upper": 0.01},
            {"labevent_id": 2, "itemid": 50915, "charttime": T0 + 1800, "storetime": None, "value": "900",
             "valuenum": 900, "valueuom": "ng/mL", "ref_range_upper": 500},                  # storetime 없음
            {"labevent_id": 3, "itemid": 50889, "charttime": T0 + 7 * 3600, "storetime": T0 + 9 * 3600, "value": "50",
             "valuenum": 50, "valueuom": "mg/L", "ref_range_upper": 5},                      # 퇴실 후 결과
            {"labevent_id": 4, "itemid": 51002, "charttime": T0 - 3600, "storetime": T0 - 600, "value": "1",
             "valuenum": 1, "valueuom": "ng/mL", "ref_range_upper": 0.04},                  # 체류 전
        ]
        now, fut, st = A.lab_records("p", rows, T0, A.ts(OUT))
        self.assertEqual([r.evidence_id for r in now], ["p-lab-1"])
        self.assertEqual(now[0].observed_at, T0 + 1800)
        self.assertEqual(now[0].recorded_at, T0 + 5400)
        self.assertEqual(now[0].node_id, "HP:0410174")                       # 트로포닌 T ≠ 트로포닌 I
        self.assertEqual([r.evidence_id for r in fut], ["p-lab-3"])
        self.assertEqual(st["no_storetime"], 1)
        self.assertEqual(st["outside_window"], 1)

    def test_v4_ecg_statements(self):
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Sinus rhythm", "Extensive ST elevation - consider pericarditis"])}
        self.assertEqual(recs["HP:0012251"].status, Status.POSITIVE)
        self.assertEqual(recs["CONCEPT:pericarditis_ecg_change"].status, Status.POSITIVE)
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Inferior ST elevation, CONSIDER ACUTE INFARCT"])}
        self.assertEqual(recs["CONCEPT:pericarditis_ecg_change"].status, Status.UNCERTAIN)   # 국소 ST 상승 → 광범위 아님
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Sinus rhythm", "Normal ECG"])}
        self.assertEqual(recs, {})                                              # v2: 언급 없음 = 미기록(음성 아님)
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Atrial flutter with 2:1 A-V block"])}
        self.assertNotIn("HP:0001678", recs)                                    # 조동 전도비는 방실 차단 질환 아님
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Sinus rhythm with 1st degree A-V block"])}
        self.assertEqual(recs["HP:0001678"].status, Status.POSITIVE)
        recs = {r.node_id: r for r in A.ecg_records("p", 9, T0, ["Borderline ST elevation, anterior leads"])}
        self.assertEqual(recs["HP:0012251"].status, Status.UNCERTAIN)
        self.assertEqual(len({r.source_id for r in A.ecg_records("p", 9, T0, ["Inferior ST elevation", "First degree A-V block",
                                                                              "Ventricular tachycardia"])}), 1)

    def test_v4_radiology_negation(self):
        cases = [
            ("No pulmonary embolism.", Status.NEGATIVE),
            ("Acute pulmonary embolism in the right lower lobe.", Status.POSITIVE),
            ("Pulmonary embolism is not seen.", Status.NEGATIVE),
            ("No central PE; subsegmental PE cannot be excluded due to motion.", Status.UNCERTAIN),
            ("Limited evaluation for pulmonary embolism.", Status.UNCERTAIN),
            ("There is no pleural effusion but there is a small pericardial effusion.", None),
        ]
        pat = A.RAD_TERMS["CONCEPT:ctpa_filling_defect"][0]
        for text, want in cases[:-1]:
            self.assertEqual(A.mention_status(text, pat)[0], want, text)
        self.assertEqual(A.mention_status(cases[-1][0], A.RAD_TERMS["HP:0001698"][0])[0], Status.POSITIVE)
        self.assertEqual(A.mention_status("No change in small pericardial effusion.", A.RAD_TERMS["HP:0001698"][0])[0],
                         Status.POSITIVE)

    def test_v4_radiology_categories(self):
        pat = A.RAD_TERMS["CONCEPT:ctpa_filling_defect"][0]
        node = "CONCEPT:ctpa_filling_defect"
        cases = [
            ("No central or segmental pulmonary embolism.", "PARTIAL_NEGATIVE", Status.UNCERTAIN),
            ("No central, segmental, or subsegmental pulmonary embolism.", "EXPLICIT_NEGATIVE", Status.NEGATIVE),
            ("No pulmonary embolism to the segmental level.", "PARTIAL_NEGATIVE", Status.UNCERTAIN),
            ("Patient with history of pulmonary embolism.", "HISTORY_MENTION", Status.UNCERTAIN),
            ("Findings suspicious for pulmonary embolism.", "SUSPECTED", Status.UNCERTAIN),
            ("Small pulmonary embolism cannot be excluded.", "CANNOT_EXCLUDE", Status.UNCERTAIN),
            ("Evaluation for pulmonary embolism is limited by respiratory motion.", "QUALITY_LIMITED", Status.UNCERTAIN),
            ("Chronic pulmonary embolism in the right lower lobe.", "CHRONIC_POSITIVE", Status.POSITIVE),
            ("Unchanged pulmonary embolism in the left lower lobe.", "PERSISTENT_POSITIVE", Status.POSITIVE),
            ("Acute pulmonary embolism.", "EXPLICIT_POSITIVE", Status.POSITIVE),
        ]
        for text, cat, st in cases:
            st_, found = A.mention_status(text, pat, node)
            self.assertEqual(found[0][2], cat, text)
            self.assertEqual(st_, st, text)
        txt = "INDICATION: eval for PE\nFINDINGS: Lungs are clear.\nIMPRESSION: Normal."
        r = A.radiology_records("p", 8, "CTA CHEST", txt, T0, T0 + 1)[0]
        ctpa = [x for x in r if x.node_id == node][0]
        self.assertEqual(ctpa.status, Status.UNCERTAIN)                         # 의뢰 사유에만 → 양성 아님, 음성도 아님
        self.assertIn("INDICATION_ONLY", ctpa.provenance)

    def test_v4_indication_excluded(self):
        body = A.report_sections(CTA_NEG)
        self.assertNotIn("r/o PE", body)
        recs, _ = A.radiology_records("p", 7, "CTA CHEST W&W/O C&RECONS, NON-CORONARY", CTA_NEG, T0 + 3600, T0 + 7200)
        r = {x.node_id: x for x in recs}
        self.assertEqual(r["CONCEPT:ctpa_filling_defect"].status, Status.NEGATIVE)
        self.assertEqual(r["HP:0001698"].status, Status.POSITIVE)
        self.assertEqual(r["CONCEPT:ctpa_filling_defect"].recorded_at, T0 + 7200)

    def test_v5_cta_without_mention_uncertain_ct_without_mention_absent(self):
        txt = "FINDINGS: Lungs are clear.\nIMPRESSION: Normal."
        r = {x.node_id: x.status for x in A.radiology_records("p", 8, "CTA CHEST", txt, T0, T0 + 1)[0]}
        self.assertEqual(r["CONCEPT:ctpa_filling_defect"], Status.UNCERTAIN)   # 검사는 했으나 판정 불가 ≠ 음성
        self.assertNotIn("HP:0001698", r)
        r = A.radiology_records("p", 8, "CHEST (PA & LAT)", txt, T0, T0 + 1)[0]
        self.assertEqual(r, [])                                                  # 흉부 X선에서 CTPA 소견 만들지 않음
        self.assertEqual(A.radiology_records("p", 8, "CTA CHEST", txt, T0, None)[0], [])   # 판독 시각 없음

    def test_cohort_icd(self):
        self.assertEqual(match_disease("I2699", 10), "DX:Pulmonary embolism")
        self.assertEqual(match_disease("41519", 9), "DX:Pulmonary embolism")
        self.assertEqual(match_disease("I313", 10), None)                      # 심낭 삼출 ≠ 심낭염
        self.assertEqual(match_disease("A150", 10), "DX:Tuberculosis")
        self.assertEqual(match_disease("I214", 10), None)

    def _virtual_timeline(self):
        st = virtual_stay()
        labs = labs_df([
            (1, 100, 500.0, 11, 51003, tstr(0.5), tstr(1.5), "0.08", 0.08, "ng/mL", None, 0.01, "abnormal", "STAT"),
            (2, 100, 500.0, 11, 50889, tstr(4.0), tstr(5.0), "40", 40.0, "mg/L", None, 5.0, "abnormal", "STAT"),
            (3, 100, 500.0, 12, 51002, tstr(7.5), tstr(9.0), "0.5", 0.5, "ng/mL", None, 0.04, "abnormal", "STAT"),
            (4, 100, 999.0, 13, 50915, tstr(-30), tstr(-29), "900", 900, "ng/mL", None, 500, "abnormal", "STAT"),
        ])
        ecg = ecg_df([(77, 100, 0.2, ["Sinus tachycardia", "Extensive ST elevation - consider pericarditis"]),
                      (78, 999, 0.3, ["Sinus rhythm"])])                       # 다른 subject → 제외
        rad = rad_df([(5, 2.0, 2.5, CTA_NEG, "CTA CHEST W&W/O C&RECONS, NON-CORONARY"),
                      (6, 50.0, 51.0, CTA_POS, "CTA CHEST")])                  # 체류 밖
        x = R.stay_records(st, labs, ecg, rad)
        return st, x

    def test_v1_v3_v6_virtual_timeline(self):
        st, x = self._virtual_timeline()
        self.assertEqual(x["stats"]["ecg_subject_mismatch"], 1)
        self.assertEqual({r.source_type for r in x["now"]},
                         {"triage_vital", "triage_chiefcomplaint", "lab", "ecg_machine", "radiology_report"})
        self.assertEqual([r.node_id for r in x["future"]], ["HP:0410173"])   # 퇴실 후 결과(트로포닌 I)
        rr = R.run_stay(G, x, "F")
        self.assertEqual(rr["checks"]["leak_or_incremental_mismatch"], 0)
        self.assertEqual(rr["checks"]["dx_node_in_evidence"], 0)
        self.assertGreater(rr["checks"]["future_records_excluded"], 0)
        i0, i1, i2 = rr["infs"]
        peri = "DX:Pericarditis"
        rule0 = {p.path_id: p.state for p in i0.diseases[peri].paths if p.rel == "RULE"}
        rule1 = {p.path_id: p.state for p in i1.diseases[peri].paths if p.rel == "RULE"}
        self.assertEqual(rule0["RULE:PERI-CRIT-2of4->DX:Pericarditis"], "UNKNOWN")
        # T1: ECG 광범위 ST 상승 + CT 심낭 삼출 → 4 중 2 충족
        self.assertEqual(rule1["RULE:PERI-CRIT-2of4->DX:Pericarditis"], "SUPPORTS")
        self.assertIn("HP:0011227", rr["steps"][1]["changed"])                # T2: CRP
        self.assertTrue(any(t.path_id.startswith("HP:0011227-SUGGESTS->DX:Pericarditis") for t in rr["steps"][1]["transitions"]))
        self.assertNotIn("HP:0410173", i2.positive_in_graph)                  # 미래 결과는 T2 에도 없음
        pe_ctpa = [p for p in i1.diseases["DX:Pulmonary embolism"].paths if p.path_id.startswith("CONCEPT:ctpa_filling_defect")]
        self.assertEqual(pe_ctpa[0].state, "NEGATED")                         # 음성 CTA → 경로 불충족(질환은 유지)

    def test_v3_checker_catches_leak(self):
        """검사기 자체 검증: 미래 결과를 T0 에 넣은(누출) 추론을 주면 불일치로 잡아야 함."""
        st, x = self._virtual_timeline()
        rr = R.run_stay(G, x, "F")
        leaky = PatientRecord("leak")
        for r in x["now"] + x["future"]:
            leaky.add(r)
        bad = [infer(G, leaky, float("inf")) for _ in x["T"]]
        self.assertGreaterEqual(R.consistency_checks(G, x, bad)["leak_or_incremental_mismatch"], 3)
        self.assertEqual(R.consistency_checks(G, x, rr["infs"])["leak_or_incremental_mismatch"], 0)

    def test_v7_not_satisfied_keeps_disease(self):
        st, x = self._virtual_timeline()
        rr = R.run_stay(G, x, "F")
        i2 = rr["infs"][2]
        self.assertEqual(set(i2.diseases), set(G.diseases()))
        self.assertIn("DX:Pulmonary embolism", [d.disease for d in i2.ranking()])
        self.assertEqual(R.RULE_KO["UNMET"], "NOT_SATISFIED")

    def test_rule_gate_unknown_not_reported_as_satisfied(self):
        pr = PatientRecord("p")
        for r in A.triage_records("p", virtual_stay(temperature=101.5), T0):
            pr.add(r)
        de = infer(G, pr, T0).diseases["DX:Tuberculosis"]
        tb = [p for p in de.paths if p.path_id.startswith("RULE:TB-HIV")][0]
        self.assertEqual(tb.state, "SUPPORTS")                                 # 엔진: 본문 충족(HIV 미기록)
        self.assertEqual(R.rule_label(tb), "BODY_SATISFIED_GATE_UNKNOWN")       # 보고: SATISFIED 아님

    def test_v5_pending_lab_counted_not_negative(self):
        st, x = self._virtual_timeline()
        self.assertEqual(x["stats"]["lab_pending_at_T2"], 1)                   # 채취 7.5h, 결과 9h > 퇴실 8h
        self.assertEqual(x["stats"]["lab_pending_at_T1"], 0)

    def test_exp01b_graph_unchanged_without_extras(self):
        g0, _ = build_real_graph(discriminators=True)
        self.assertEqual(len(g0.nodes), 91)
        self.assertEqual(sum(len(v) for v in g0.out.values()), 138)


class TReview(unittest.TestCase):
    def test_score_pending_and_confusion(self):
        import csv as _csv
        import tempfile
        import review_tools as RT
        d = Path(tempfile.mkdtemp())
        cols = ["row_id", "node", "auto_v1_status", "auto_v2_status", "auto_v2_category"] + RT.HUMAN_COLS
        rows = [dict(zip(cols, [1, "n", "POSITIVE", "POSITIVE", "EXPLICIT_POSITIVE", "", "", "", "", "", ""])),
                dict(zip(cols, [2, "n", "POSITIVE", "UNCERTAIN", "SUSPECTED", "", "", "", "", "", ""]))]
        with open(d / "a.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = _csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
        RT.score(d / "a.csv", d / "o1")
        r = json.loads((d / "o1" / "review_score_public.json").read_text(encoding="utf-8"))
        self.assertEqual(r["review_status"], "REVIEW_PENDING")                  # 사람 판정 없으면 검증 완료 아님
        rows[0]["human_status"], rows[1]["human_status"] = "POSITIVE", "POSITIVE"
        rows[1]["expert_needed"] = ""
        with open(d / "b.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = _csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
        RT.score(d / "b.csv", d / "o2")
        r = json.loads((d / "o2" / "review_score_public.json").read_text(encoding="utf-8"))
        self.assertEqual(r["review_status"], "COMPLETE")
        self.assertEqual(r["agreement_auto_v1_status"], [2, 2])
        self.assertEqual(r["agreement_auto_v2_status"], [1, 2])
        self.assertIn("SUSPECTED|human=POSITIVE|auto=UNCERTAIN", r["v2_errors_by_category"])


if __name__ == "__main__":
    unittest.main()
