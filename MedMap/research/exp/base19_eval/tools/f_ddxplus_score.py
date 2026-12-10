"""BASE-19 F — DDXPlus 퇴행 시험 전체 지표(79회차 2차 지시 7항). BASE-16 채점 코드(b16_score.main, 무수정)를 그대로 쓰되
출력 폴더만 새 폴더로 바꿔(원 score_b16.json 덮어쓰기 금지) 엔진 질문 경로 예측(f_ddxplus_regression.py)으로 채점하고,
BASE-16 원 채점 결과와 모든 숫자 지표를 대조한다(판단 검증·같은 경고량·대안 제시·질문 효율·자동 종료·BASD 공정 비교 등 BASE-16 이 계산하는 전부).
교체 정책: MEDMAP·MEDMAP_KQ·SW_FIX2·SW_SOFT·MEDMAP_NOHYP·SW_ADAPT·M16(엔진 medmap_core 경로). 나머지 정책은 BASE-16 예측 그대로(같은 기준선).
출력: base19_eval/outputs/f_ddxplus/score_b19/{score_b16.json, compare_vs_base16.json}"""
import json, shutil, sys
from pathlib import Path
EXP = Path(__file__).resolve().parents[2]
SRC = EXP / "base16_eval" / "outputs" / "b16"
NEW = EXP / "base19_eval" / "outputs" / "f_ddxplus"
DST = NEW / "score_b19"
DST.mkdir(parents=True, exist_ok=True)
for f in SRC.iterdir():
    if f.is_file() and not f.name.startswith("pred_") and f.name != "score_b16.json":
        shutil.copy2(f, DST / f.name)
for name in ("DEV", "EVAL16"):
    for ph in ("1", "2"):
        old = {r["i"]: r for r in map(json.loads, (SRC / f"pred_{name}_P{ph}.jsonl").read_text().splitlines())}
        new = {r["i"]: r for r in map(json.loads, (NEW / f"pred_{name}_P{ph}.jsonl").read_text().splitlines())}
        out = []
        for i, r in old.items():
            r = dict(r)
            if i in new:
                for k, v in new[i].items():
                    if k not in ("i", "type", "H", "Hi", "truth", "ti"):
                        r[k] = v
            out.append(r)
        (DST / f"pred_{name}_P{ph}.jsonl").write_text("\n".join(json.dumps(x) for x in out) + "\n")
sys.path.insert(0, str(EXP / "base16_eval" / "tools"))
import b16_score as S
S.OUTD = DST
S.main()
a = json.loads((SRC / "score_b16.json").read_text())
b = json.loads((DST / "score_b16.json").read_text())
diffs, n = [], 0
def walk(x, y, p=""):
    global n
    if isinstance(x, dict) and isinstance(y, dict):
        for k in set(x) | set(y):
            walk(x.get(k), y.get(k), f"{p}/{k}")
    elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        for i, (u, v) in enumerate(zip(x, y)):
            walk(u, v, f"{p}[{i}]")
    elif isinstance(x, (int, float)) and isinstance(y, (int, float)) and not isinstance(x, bool):
        n += 1
        if abs(x - y) > 1e-12:
            diffs.append((p, x, y))
    elif x != y:
        diffs.append((p, str(x)[:40], str(y)[:40]))
walk(a, b)
res = {"numeric_fields_compared": n, "n_diffs": len(diffs), "diffs_first20": diffs[:20],
       "verdict": "IDENTICAL_ALL_METRICS" if not diffs else "DIFFERS"}
(DST / "compare_vs_base16.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str))
print(json.dumps({k: res[k] for k in ("numeric_fields_compared", "n_diffs", "verdict")}))
