"""eval_combo89 결과 채점 → outputs/combo89/score_combo89.json · tables_combo89.md (표 숫자는 모두 이 스크립트가 계산)."""
from __future__ import annotations

import json
import statistics as st
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
import sys
OD = HERE / (sys.argv[1] if len(sys.argv) > 1 else "outputs/combo89")
TARGET = {"Pulmonary embolism": "MM:PE", "Pneumonia": "MM:PNEUMONIA", "Acute COPD exacerbation / infection": "MM:COPD_EXACERBATION",
          "Possible NSTEMI / STEMI": "MM:MYOCARDIAL_INFARCTION", "Pulmonary neoplasm": "MM:LUNG_CANCER", "Anemia": "MM:IRON_DEFICIENCY_ANEMIA",
          "Acute pulmonary edema": "MM:HEART_FAILURE"}


def pct(x, n):
    return round(100 * x / n, 1) if n else None


def score():
    rows = [json.loads(x) for x in (OD / "pred_combo89.jsonl").read_text(encoding="utf-8").splitlines() if x]
    res = {}
    for kind in ("PAIR_TARGET", "PAIR_ANY", "SINGLE_TARGET", "SINGLE_ANY"):
        for cond in ("full", "vocab", "common"):
            rs = [r for r in rows if r["kind"] == kind]
            n = len(rs)
            pair = kind.startswith("PAIR")
            m = {"n": n}
            ks = [r[cond]["cover_k"] for r in rs]
            m["cover_k_dist"] = {str(k): ks.count(k) for k in sorted(set(ks), key=lambda z: -1 if z is None else z)}
            m["cover_flag_ge2_pct"] = pct(sum(1 for k in ks if k is not None and k >= 2), n)
            m["n_obs_median"] = st.median(r[cond]["n_obs"] for r in rs)
            m["cover_union_size_mean"] = round(st.mean(len(r[cond]["cover_union"]) for r in rs), 2)
            m["n_covers_median"] = st.median(r[cond]["n_covers"] for r in rs)
            if pair:
                tr = [set(r["truth"]) for r in rs]
                m["cover_pair_any_pct"] = pct(sum(1 for r, t in zip(rs, tr) if any(set(c) == t for c in r[cond]["covers"])), n)
                m["cover_pair_unique_pct"] = pct(sum(1 for r, t in zip(rs, tr) if r[cond]["n_covers"] == 1 and set(r[cond]["covers"][0]) == t), n)
                m["cover_union_has_both_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["cover_union"])), n)
                # 같은 후보 개수: 사례마다 최소 설명 합집합 크기 u 만큼 제품 모델 상위 u(모델 순위는 상위 15까지 저장)
                if "model_top" in rs[0][cond]:
                    hit = [t <= set(r[cond]["model_top"][:max(1, len(r[cond]["cover_union"]))]) for r, t in zip(rs, tr)]
                    m["model_at_cover_budget_pct"] = pct(sum(hit), n)
                    m["cover_union_gt5_n"] = sum(1 for r in rs if len(r[cond]["cover_union"]) > 15)
                for k in (2, 3, 5):
                    m[f"single_top{k}_both_pct"] = pct(sum(1 for r in rs if r[cond][f"single_top{k}"]), n)
                    m[f"single_top{k}_both_pess_pct"] = pct(sum(1 for r in rs if r[cond][f"single_top{k}_pess"]), n)
                    if "model_top" in rs[0][cond]:
                        m[f"model_top{k}_both_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["model_top"][:k])), n)
            else:
                m["single_top1_pct"] = pct(sum(1 for r in rs if r[cond]["single_top1"]), n)
                if "model_top" in rs[0][cond]:
                    m["model_top1_pct"] = pct(sum(1 for r in rs if r[cond]["model_top"][:1] == r["truth"][:1]), n)
                m["cover_contains_truth_pct"] = pct(sum(1 for r in rs if any(r["truth"][0] in c for c in r[cond]["covers"])), n)
            if "cover7_k" in rs[0][cond]:   # 판단 지식 7질환 범위로 좁힌 최소 설명 vs 같은 범위로 좁힌 모델 순위
                m["cover7_flag_ge2_pct"] = pct(sum(1 for r in rs if (r[cond]["cover7_k"] or 0) >= 2), n)
                fl = [r for r in rs if (r[cond]["cover7_k"] or 0) >= 2]
                # 결과를 본 뒤 정한 규칙(개발 자료): 범위 밖 증상이 있으면 동반 질환 경고 대신 '범위 밖 원인 먼저' — 그 뒤 남는 동반 질환 경고 비율
                m["cover7_flag_after_scope_rule_pct"] = pct(sum(1 for r in rs if (r[cond]["cover7_k"] or 0) >= 2 and r[cond]["n_obs"] == r[cond]["n_obs7"]), n)
                m["cover7_flag_with_out_of_scope_pct"] = round(100 * sum(1 for r in fl if r[cond]["n_obs"] > r[cond]["n_obs7"]) / len(fl), 1) if fl else None
                if pair and kind == "PAIR_TARGET":
                    tr = [set(r["truth"]) for r in rs]
                    m["cover7_pair_unique_pct"] = pct(sum(1 for r, t in zip(rs, tr) if r[cond]["n_covers7"] == 1 and set(r[cond]["covers7"][0]) == t), n)
                    m["cover7_pair_any_pct"] = pct(sum(1 for r, t in zip(rs, tr) if any(set(c) == t for c in r[cond]["covers7"])), n)
                    m["cover7_union_has_both_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["cover7_union"])), n)
                    m["cover7_union_size_mean"] = round(st.mean(len(r[cond]["cover7_union"]) for r in rs), 2)
                    m["model7_top2_both_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["model_top7"][:2])), n)
                    m["model7_at_cover7_budget_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["model_top7"][:max(1, len(r[cond]["cover7_union"]))])), n)
            if "cover7c_k" in rs[0][cond]:   # 제품(웹 explain89.js)과 같은 계산 — 개념 단위 + 지침 기준 관찰, 위험 요인 제외
                m["cover7c_flag_ge2_pct"] = pct(sum(1 for r in rs if (r[cond]["cover7c_k"] or 0) >= 2), n)
                m["cover7c_flag_after_scope_rule_pct"] = pct(sum(1 for r in rs if (r[cond]["cover7c_k"] or 0) >= 2 and r[cond]["n_obs_c"] == r[cond]["n_obs7c"]), n)
                if kind == "PAIR_TARGET":
                    tr = [set(r["truth"]) for r in rs]
                    m["cover7c_pair_unique_pct"] = pct(sum(1 for r, t in zip(rs, tr) if r[cond]["n_covers7c"] == 1 and set(r[cond]["covers7c"][0]) == t), n)
                    m["cover7c_pair_any_pct"] = pct(sum(1 for r, t in zip(rs, tr) if any(set(c) == t for c in r[cond]["covers7c"])), n)
                    m["cover7c_union_size_mean"] = round(st.mean(len(r[cond]["cover7c_union"]) for r in rs), 2)
                    m["model7_at_cover7c_budget_pct"] = pct(sum(1 for r, t in zip(rs, tr) if t <= set(r[cond]["model_top7"][:max(1, len(r[cond]["cover7c_union"]))])), n)
            if cond == "common" and kind.endswith("TARGET") and "b11f" in rs[0][cond]:
                mm = [{TARGET[t] for t in r["truth"]} for r in rs]
                cand = [[c for c, _ in r[cond]["b11f"]] for r in rs]
                m["b11f_err"] = sum(1 for c in cand if any(str(x).startswith("ERROR") for x in c))
                m["b11f_has_all_truth_pct"] = pct(sum(1 for c, t in zip(cand, mm) if t <= set(c)), n)
                m["b11f_has_any_truth_pct"] = pct(sum(1 for c, t in zip(cand, mm) if t & set(c)), n)
                m["b11f_n_cand_mean"] = round(st.mean(len(c) for c in cand), 2)
                m["b11f_other_than_truth_pct"] = pct(sum(1 for c, t in zip(cand, mm) if set(c) - t), n)
            res[f"{kind}|{cond}"] = m
    (OD / "score_combo89.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return res


def tables(res):
    L = ["# 복합질환 최소 설명 평가표(자동 생성 — tools/score_combo89.py)", "",
         "자료: DDXPlus validate(합성·개발 자료). 두 질환 환자 증거 합집합. full = 전체 증거, vocab = 통합 어휘로 표현 가능한 증거만, common = 판단 엔진 대응 증거 12개만.",
         "주의: 최소 설명은 DDXPlus 생성기와 같은 질환 지식을 쓴다(순환 — 상한 확인). 제품 모델은 DDXPlus 학습 자료로 학습. 임상 성능 아님.", ""]
    L += ["## 두 질환 혼합 사례 — 정답 쌍 회수", "",
          "같은 후보 개수 비교: 최소 설명 합집합(정답 쌍 포함 여부) vs 제품 모델 상위 u(u = 그 사례 합집합 크기, 모델 순위 상위 15까지 저장, u>15 는 15).", "",
          "| 사례 | 입력 | n | 최소 설명 합집합에 둘 다 | 제품 모델 상위 u 에 둘 다 | u>15 사례 수 |", "|---|---|---|---|---|---|"]
    for kind in ("PAIR_TARGET", "PAIR_ANY"):
        for cond in ("full", "vocab", "common"):
            m = res[f"{kind}|{cond}"]
            L.append(f"| {kind} | {cond} | {m['n']} | {m['cover_union_has_both_pct']} | {m.get('model_at_cover_budget_pct')} | {m.get('cover_union_gt5_n')} |")
    L += ["", "| 사례 | 입력 | n | 관찰 증상(중앙) | 최소 설명 크기 분포 | 최소 설명 = 정답 쌍(여럿 중 하나) | 최소 설명 = 정답 쌍(하나뿐) | 최소 설명 개수(중앙) | 최소 설명 합집합 크기(평균) | 단일 순위 상위2 둘 다(비관) | 상위3(비관) | 상위5(비관) | 제품 모델 상위2 둘 다 | 상위3 | 상위5 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for kind in ("PAIR_TARGET", "PAIR_ANY"):
        for cond in ("full", "vocab", "common"):
            m = res[f"{kind}|{cond}"]
            L.append(f"| {kind} | {cond} | {m['n']} | {m['n_obs_median']} | {m['cover_k_dist']} | {m['cover_pair_any_pct']} | {m['cover_pair_unique_pct']} | {m['n_covers_median']} | {m['cover_union_size_mean']} | "
                     f"{m['single_top2_both_pct']}({m['single_top2_both_pess_pct']}) | {m['single_top3_both_pct']}({m['single_top3_both_pess_pct']}) | {m['single_top5_both_pct']}({m['single_top5_both_pess_pct']}) | "
                     f"{m.get('model_top2_both_pct')} | {m.get('model_top3_both_pct')} | {m.get('model_top5_both_pct')} |")
    L += ["", "## 단일 질환 사례 — 동반 질환 오경고(최소 설명 크기 ≥2)", "",
          "| 사례 | 입력 | n | 오경고(%) | 최소 설명에 정답 포함 | 단일 순위 1위 정답 | 제품 모델 1위 정답 | 최소 설명 개수(중앙) |", "|---|---|---|---|---|---|---|---|"]
    for kind in ("SINGLE_TARGET", "SINGLE_ANY"):
        for cond in ("full", "vocab", "common"):
            m = res[f"{kind}|{cond}"]
            L.append(f"| {kind} | {cond} | {m['n']} | {m['cover_flag_ge2_pct']} | {m['cover_contains_truth_pct']} | {m['single_top1_pct']} | {m.get('model_top1_pct')} | {m['n_covers_median']} |")
    if "cover7_pair_unique_pct" in res["PAIR_TARGET|full"]:
        L += ["", "## 판단 지식 7질환 범위로 좁힌 비교(89회차 2차 — 후보를 판단 지식이 있는 질환으로 한정, 범위 밖 증상은 따로 알림)", "",
              "| 입력 | n | 좁힌 최소 설명 = 정답 쌍(하나뿐) | 정답 쌍(여럿 중 하나) | 합집합에 둘 다 | 합집합 크기(평균) | 좁힌 모델 상위2 둘 다 | 좁힌 모델 상위 u 둘 다 |", "|---|---|---|---|---|---|---|---|"]
        for cond in ("full", "vocab", "common"):
            m = res[f"PAIR_TARGET|{cond}"]
            L.append(f"| {cond} | {m['n']} | {m['cover7_pair_unique_pct']} | {m['cover7_pair_any_pct']} | {m['cover7_union_has_both_pct']} | {m['cover7_union_size_mean']} | {m['model7_top2_both_pct']} | {m['model7_at_cover7_budget_pct']} |")
        L += ["", "동반 질환 경고(좁힌 최소 설명 크기 ≥2) 비율 — 단일 질환 사례는 오경고. '규칙 후' = 범위 밖 증상이 있으면 동반 질환 경고 대신 '범위 밖 원인 먼저' 안내(이 결과를 본 뒤 정한 규칙 — 개발 자료, 독립 확인 아님)", "", "| 사례 | full | vocab | common |", "|---|---|---|---|"]
        for kind in ("SINGLE_TARGET", "SINGLE_ANY", "PAIR_TARGET", "PAIR_ANY"):
            L.append(f"| {kind} | " + " | ".join(f"{res[f'{kind}|{c}']['cover7_flag_ge2_pct']} (범위 밖 알림 동반 {res[f'{kind}|{c}']['cover7_flag_with_out_of_scope_pct']}) → 규칙 후 {res[f'{kind}|{c}']['cover7_flag_after_scope_rule_pct']}" for c in ("full", "vocab", "common")) + " |")
    if "cover7c_pair_unique_pct" in res["PAIR_TARGET|full"]:
        L += ["", "## 제품과 같은 계산(COVER7C — 웹 explain89.js 와 동일: 개념 단위, 판단 지식 질환은 지침 기준 관찰 포함, 위험 요인 제외)", "",
              "| 입력 | 정답 쌍(하나뿐) | 정답 쌍(여럿 중 하나) | 합집합 크기 | 좁힌 모델 상위2 | 단일·범위 밖 질환 오경고 → 규칙 후 | 단일·범위 안 질환 오경고 |", "|---|---|---|---|---|---|---|"]
        for cond in ("full", "vocab", "common"):
            m, sa, stg = res[f"PAIR_TARGET|{cond}"], res[f"SINGLE_ANY|{cond}"], res[f"SINGLE_TARGET|{cond}"]
            L.append(f"| {cond} | {m['cover7c_pair_unique_pct']} | {m['cover7c_pair_any_pct']} | {m['cover7c_union_size_mean']} | {m['model7_top2_both_pct']} | {sa['cover7c_flag_ge2_pct']} → {sa['cover7c_flag_after_scope_rule_pct']} | {stg['cover7c_flag_ge2_pct']} |")
    L += ["", "## BASE-11 복합질환 검토(F) — 판단 엔진 10질환 범위, common 입력", "",
          "| 사례 | n | 정답 질환 모두 후보 | 정답 중 하나라도 후보 | 후보 수(평균) | 정답 밖 후보 있음 | 오류 |", "|---|---|---|---|---|---|---|"]
    for kind in ("PAIR_TARGET", "SINGLE_TARGET"):
        m = res[f"{kind}|common"]
        if "b11f_has_all_truth_pct" in m:
            L.append(f"| {kind} | {m['n']} | {m['b11f_has_all_truth_pct']} | {m['b11f_has_any_truth_pct']} | {m['b11f_n_cand_mean']} | {m['b11f_other_than_truth_pct']} | {m['b11f_err']} |")
    (OD / "tables_combo89.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    tables(score())
