"""6차 판단 검증형 학습 1·2단계(개발 분할 교차검증만, 평가 분할 읽지 않음). 조건: docs/PREREG_JUDGE92.md
J1  판단 아는 검증 모델: 환자 자료 + 의사 판단(응급실 진단·진단 목록·투약) + MedMap 판정 → '이 판단이 퇴원 때 바뀜' (= 5차 N3 와 같은 입력)
J0b 판단 모르는 모델: 환자 자료만 → 같은 정답(판단 정보의 효과 = J1 − J0b)
J0s 2차 의견 방식: 환자 자료만으로 퇴원 질환 5개 확률 학습 → 의사 판단 질환의 확률이 낮을수록 경고(의사 판단은 비교에만)
R   MedMap 규칙
2단계(대안 질환): 경고 + 실제 퇴원 질환을 대안 1개로 맞힘 — J0s 대안(의사 판단 제외 최고 확률), MedMap 대안 목록, J1 경고 + J0s 대안
보고: 같은 경고량(MedMap 경고 비율) 탐지 수, 양성 예측도, AUROC, 겹별 값. 출력 outputs/judge92_cv.json(집계만)."""
import hashlib, json, sys
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
H90 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H90 / "tools"))
import same_budget90 as SB  # noqa: E402
import hybrid90 as HY  # noqa: E402
import train91 as T  # noqa: E402

DZS = SB.DZS
GB = T.GB
JUDGMENT_KEYS = ("eddx", "edmed")  # 의사 판단에 따라 달라지는 추가 특징(진단 목록·응급실 투약)


def patient_only(ex, demo):
    def extra(r):
        d = demo.get(str(r["stay_id"]), {})
        e = {k: v for k, v in ex.get(str(r["stay_id"]), {}).items() if not k.startswith(JUDGMENT_KEYS)}
        return {**e, f"sex={d.get('gender')}": 1.0, f"arrival={d.get('arrival_transport')}": 1.0}
    return extra


def main():
    dev, _, mm, ex, demo = T.load()
    fdz = HY.final_dz_map()
    rate = sum(SB.concern(mm[r["stay_id"]]) for r in dev) / len(dev)
    res = {k: {"detect": [], "ppv": [], "auroc": []} for k in ("J1", "J0b", "J0s", "R")}
    alt = {k: [] for k in ("R_alt", "J0s_alt_on_J0s_alert", "J0s_alt_on_J1_alert", "R_alt_on_J1_alert")}
    n_need = []
    for f in range(5):
        tr = [r for r in dev if T.fold(r["subject_id"]) != f]
        te = [r for r in dev if T.fold(r["subject_id"]) == f]
        yt, ye = T.y(tr), T.y(te)
        K = round(rate * len(te))
        # J1
        e1 = T.min_count_extra(tr, T.make_extra(mm, ex, demo, True))
        A, B = HY.matrix(tr, te, True, e1)
        s = {"J1": HistGradientBoostingClassifier(**GB).fit(A, yt).predict_proba(B)[:, 1]}
        # J0b: 응급실 진단 원-핫 없음, 판단 특징 없음
        e0 = T.min_count_extra(tr, patient_only(ex, demo))
        A, B = HY.matrix(tr, te, False, e0)
        s["J0b"] = HistGradientBoostingClassifier(**GB).fit(A, yt).predict_proba(B)[:, 1]
        # J0s: 퇴원 질환 X 확률(환자 자료만), 경고 점수 = 1 − P(의사 판단 질환)
        pX = {}
        for X in DZS:
            yX = np.array([1 if X in fdz.get(r["stay_id"], []) else 0 for r in tr])
            pX[X] = HistGradientBoostingClassifier(**GB).fit(A, yX).predict_proba(B)[:, 1]
        s["J0s"] = np.array([1 - pX[r["ed_dz"]][i] for i, r in enumerate(te)])
        s["R"] = np.array([1.0 if SB.concern(mm[r["stay_id"]]) else 0.0 for r in te])
        alerts = {}
        for k, p in s.items():
            a = HY.topk(te, p, K)
            alerts[k] = a
            d = sum(a[r["stay_id"]] for r in te if r["label"] == "NOT_AT_DISCHARGE")
            res[k]["detect"].append(d)
            res[k]["ppv"].append(round(d / max(1, sum(a.values())), 3))
            res[k]["auroc"].append(round(roc_auc_score(ye, p), 3))
        # 2단계 대안 질환
        need = [(i, r) for i, r in enumerate(te) if r["label"] == "NOT_AT_DISCHARGE" and set(fdz.get(r["stay_id"], [])) & (set(DZS) - {r["ed_dz"]})]
        n_need.append(len(need))
        top_alt = lambda i, r: max((X for X in DZS if X != r["ed_dz"]), key=lambda X: pX[X][i])  # noqa: E731
        mm_alt = lambda r: set((mm[r["stay_id"]].get("alts") or []) + (mm[r["stay_id"]].get("comorb") or []))  # noqa: E731
        alt["R_alt"].append(sum(1 for i, r in need if alerts["R"][r["stay_id"]] and mm_alt(r) & set(fdz[r["stay_id"]])))
        alt["J0s_alt_on_J0s_alert"].append(sum(1 for i, r in need if alerts["J0s"][r["stay_id"]] and top_alt(i, r) in fdz[r["stay_id"]]))
        alt["J0s_alt_on_J1_alert"].append(sum(1 for i, r in need if alerts["J1"][r["stay_id"]] and top_alt(i, r) in fdz[r["stay_id"]]))
        alt["R_alt_on_J1_alert"].append(sum(1 for i, r in need if alerts["J1"][r["stay_id"]] and mm_alt(r) & set(fdz[r["stay_id"]])))
    out = {"protocol": "docs/PREREG_JUDGE92.md", "dev_n": len(dev), "dev_not": int(sum(T.y(dev))),
           "step1": {k: {"detect_sum": sum(v["detect"]), **v, "auroc_mean": round(sum(v["auroc"]) / 5, 3)} for k, v in res.items()},
           "step2_alt": {"n_need": sum(n_need), **{k: {"sum": sum(v), "per_fold": v} for k, v in alt.items()}}}
    (H90 / "outputs/judge92_cv.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("JUDGE92_DONE")


if __name__ == "__main__":
    main()
