"""구조적 논증 시험: 손으로 계산한 정답(지시 6절 세 상황 + Dung 고전 예) + 무작위 작은 틀에서 grounded = 정의 기반 완전 탐색(최소 완전 확장).
자체 개발 시험. 실행: ~/ai_env/bin/python -I tests/test_argumentation.py → outputs/test_argumentation.json, 종료 코드 = 실패 수."""
import json
import random
import sys
from pathlib import Path

H = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(H))
from vcore.argumentation import AF, Rule, grounded_by_brute  # noqa: E402

RES = []


def check(name, cond, detail=None):
    RES.append({"name": name, "pass": bool(cond), "detail": detail})


# 1) 인용 검사 '양성' 주장이 실제로는 대기 → 전제 공격(UNDERMINE) → 결론 미수용(다른 근거 없음)
af = AF({"ctpa_positive": {"kind": "CITED", "ok": False, "note": "기록상 대기"}}, [Rule("R1", ("ctpa_positive",), "PE", source="ESC")])
check("H1 인용 전제 대기 → 결론 거부", af.status_of("PE") == "REJECTED", af.explain("PE"))
check("H1 공격 종류 = UNDERMINE", any(k.startswith("UNDERMINE") for _s, _t, k, _w in af.attacks))
# 2) 검사 결과는 실제 양성이나 그 조건에서 단독 확정 불가 → 추론 공격(UNDERCUT), 전제는 수용
af = AF({"ddimer_pos": {"kind": "OBSERVED"}, "ddimer_nonspecific": {"kind": "OBSERVED"}},
        [Rule("R1", ("ddimer_pos",), "PE_confirmed", exceptions=("ddimer_nonspecific",), source="ESC")])
IN, OUT, U = af.grounded()
prem = af.by_concl["ddimer_pos"][0]
check("H2 전제 수용·결론 거부(추론 공격)", prem in IN and af.status_of("PE_confirmed") == "REJECTED", af.explain("PE_confirmed"))
check("H2 공격 종류 = UNDERCUT", any(k == "UNDERCUT" for _s, _t, k, _w in af.attacks))
# 3) 인용 근거 하나는 틀렸으나 다른 독립 근거 존재 → 가설 수용 유지, 틀린 근거 논증만 거부
af = AF({"fpg_140": {"kind": "CITED", "ok": False, "note": "기록 130"}, "a1c_7": {"kind": "OBSERVED"}},
        [Rule("R1", ("fpg_140",), "T2D_supported"), Rule("R2", ("a1c_7",), "T2D_supported")])
ex = af.explain("T2D_supported")
check("H3 결론 수용 유지(독립 근거)", af.status_of("T2D_supported") == "ACCEPTED", ex)
check("H3 틀린 근거 논증은 OUT", any(r["label"] == "OUT" for r in ex) and any(r["label"] == "IN" for r in ex))
# 4) 반박(REBUT): 취소 가능 결론 vs 엄격 결론 — 엄격이 이김
af = AF({"ctpa_normal_lowprob": {"kind": "OBSERVED"}, "chest_pain": {"kind": "OBSERVED"}},
        [Rule("R1", ("chest_pain",), "PE"), Rule("R2", ("ctpa_normal_lowprob",), "~PE", strict=True)])
check("H4 엄격 반대 결론이 취소 가능 결론을 이김", af.status_of("PE") == "REJECTED" and af.status_of("~PE") == "ACCEPTED")
# 5) 취소 가능 대 취소 가능 반박 → 둘 다 UNDECIDED(grounded 회의적)
af = AF({"a": {"kind": "OBSERVED"}, "b": {"kind": "OBSERVED"}}, [Rule("R1", ("a",), "X"), Rule("R2", ("b",), "~X")])
check("H5 대칭 반박 → 미결정", af.status_of("X") == "UNDECIDED" and af.status_of("~X") == "UNDECIDED")
# 6) 연쇄 방어: 예외 사실 자체가 반박당하면 원 규칙 복원
af = AF({"p": {"kind": "OBSERVED"}, "e_claim": {"kind": "CITED", "ok": False, "note": "확인 안 됨"}},
        [Rule("R1", ("p",), "C", exceptions=("e",)), Rule("R2", ("e_claim",), "e")])
check("H6 예외 근거가 무너지면 결론 복원", af.status_of("C") == "ACCEPTED", af.explain("C"))

# 7) 무작위 작은 틀: grounded == 정의 기반 완전 탐색
rng = random.Random(7)
mism, n_cmp = 0, 0
for it in range(400):
    facts = [f"f{i}" for i in range(rng.randint(1, 3))]
    prem = {f: {"kind": rng.choice(["OBSERVED", "CITED"]), "ok": rng.random() > 0.3} for f in facts}
    concl = ["X", "~X", "Y", "~Y", "e1"]
    rules = []
    for r in range(rng.randint(1, 5)):
        ps = tuple(rng.sample(facts + ["Y", "e1"], k=1))
        c = rng.choice(concl)
        if c in ps:
            continue
        rules.append(Rule(f"R{r}", ps, c, strict=rng.random() < 0.2, exceptions=tuple(rng.sample(["e1", "Y"], k=rng.randint(0, 1)))))
    af = AF(prem, rules)
    g = grounded_by_brute(af)
    if g is None:
        continue
    IN, _o, _u = af.grounded()
    n_cmp += 1
    if IN != g:
        mism += 1
check(f"R 무작위 틀 grounded = 완전 탐색(비교 {n_cmp})", mism == 0 and n_cmp > 150, {"mismatch": mism, "n": n_cmp})

fails = sum(not r["pass"] for r in RES)
(H / "outputs").mkdir(exist_ok=True)
(H / "outputs" / "test_argumentation.json").write_text(json.dumps({"fails": fails, "rows": RES}, ensure_ascii=False, indent=1, default=str))
for r in RES:
    print("PASS" if r["pass"] else "FAIL", r["name"])
sys.exit(fails)
