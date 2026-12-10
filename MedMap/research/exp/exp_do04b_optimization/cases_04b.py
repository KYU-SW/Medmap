"""04B 신규 반례(실행 전 고정, 2026-11-25) + 사양 §24 28항목 대응표 + 무작위 추상 그래프 생성기. 추상 합성 규칙 — 의학 지식 아님.

모든 사례의 1차 기대: 04B-B3~B6·INC 결과가 04B-B0 와 의미 동일(compare 빈 결과). 사례별 추가 기대는 EXTRA 에.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

D04 = Path(__file__).resolve().parents[1] / "exp_do04_patient_kg_reasoning"
sys.path.insert(0, str(D04))
from cases.abstract_cases import E, M, R, REC, t  # noqa: E402


def cases():
    C = []
    a = lambda cid, mods, rec, note: C.append((cid, mods, rec, note))  # noqa: E731
    a("N01", [M("X", "X", [R("x_do", ("s",), "do:a", exc=("m3",)), R("m1", ("d",), "m1", kind="STRICT"), R("m2", ("m1",), "m2", kind="STRICT"),
                           R("m3r", ("m2",), "m3", kind="STRICT")])], REC([E("e1", "s"), E("e2", "d")]), "깊은 위치의 예외")
    a("N02", [M("X", "X", [R("x_safe", (), "do:CONSIDER:safety_check"), R("x_cue", ("s",), "cue:X")])], REC([E("e9", "unrelated")]),
      "관측과 연결 안 된 필수 규칙(요구 원자 없음)")
    a("N04", [M("X", "X", [R("x1", ("p1",), "cue:X"), R("x2", ("p2",), "weak:X", cond=("c1",))])], REC([E("e9", "unrelated")]), "모든 정보 미확인 질병")
    a("N05", [M("X", "X", [R("x1", ("-s1",), "do:b")])], REC([E("e1", "s1", "ABSENT")]), "부정 조건으로만 활성화")
    a("N06", [M("X", "X", [R("x_do", ("s",), "do:a", exc=("e1",)), R("x_e1", ("p",), "e1", exc=("e2",))])], REC([E("a", "s"), E("b", "p"), E("c", "e2")]),
      "예외가 다른 예외를 무효화")
    a("N07", [M("X", "X", [R("x1", ("s1",), "cue:X"), R("x2", ("s2",), "cue:X")])], REC([E("a", "s1"), E("b", "s2")]), "여러 규칙이 한 결론 지지")
    a("N09", [M("X", "X", [R("x1", ("s",), "m", kind="STRICT"), R("x2", ("m",), "do:z")]), M("Y", "Y", [R("y1", ("m",), "cue:Y")])],
      REC([E("a", "s")]), "새 결론이 다른 모듈 규칙 활성화")
    a("N10", [M("X", "X", [R("x1", ("a",), "b", kind="STRICT")]), M("Y", "Y", [R("y1", ("b",), "a", kind="STRICT"), R("y2", ("b",), "cue:Y")])],
      REC([E("e9", "unrelated")]), "모듈 간 순환(근거 없음)")
    a("N11", [M("X", "X", [R("x1", ("q",), "q", kind="DEFEASIBLE"), R("x2", ("q",), "cue:X")])], REC([E("e9", "unrelated")]), "자기 지지 규칙")
    a("N12", [M("X", "X", [R("x1", ("-b",), "a")]), M("Y", "Y", [R("y1", ("-a",), "b")])], REC([E("e9", "unrelated")]), "부정이 포함된 순환")
    a("N13", [M("X", "X", [R("x1", ("s",), "cue:X")])], REC([E("a", "s", source_event_key="K", source_doc="d1"), E("b", "s", source_event_key="K", source_doc="d2"),
                                                          E("c", "s", temporality="HISTORICAL", available_at=t(-500000))]), "같은 사건 중복·다른 시점")
    a("N17", [M("X", "X", [R("x1", ("s",), "do:a")]), M("Y", "Y", [R("y1", ("u",), "do:b")], cons=[{"id": "K", "type": "MUTEX", "actions": ["do:a", "do:b"]}])],
      REC([E("a", "s"), E("b", "u")]), "양립 불가 행동")
    a("N18", [M("X", "X", [R("x1", ("s",), "do:a", cond=("c",))])], REC([E("a", "s"), E("b", "c", "PENDING")]), "단순 정보 부족(논증 불필요)")
    a("N19", [M("X", "X", [R("x1", ("s",), "do:a")]), M("Y", "Y", [R("y1", ("u",), "-do:a")])], REC([E("a", "s"), E("b", "u")]), "실제 논증 충돌")
    a("N21", [M("X", "X", [R("x1", ("s",), "do:INITIATE:k"), R("x2", ("cK",), "-do:INITIATE:k", kind="STRICT")])], REC([E("a", "s"), E("b", "cK")]),
      "안전 금지 규칙(엄격)")
    a("N22", [M("X", "X", [R("x1", ("s",), "cue:X", status="PROHIBITED"), R("x2", ("s",), "cue:X", status="REFERENCE_ONLY")])], REC([E("a", "s")]),
      "금지·참조 규칙 실행 시도")
    return C


EXTRA = {
    "N01": lambda r: r.claims.get("do:a") == "REJECTED",
    "N02": lambda r: r.claims.get("do:CONSIDER:safety_check") == "ACCEPTED",
    "N05": lambda r: r.claims.get("do:b") == "ACCEPTED",
    "N06": lambda r: r.claims.get("do:a") == "ACCEPTED",
    "N09": lambda r: r.claims.get("cue:Y") == "ACCEPTED" and r.claims.get("do:z") == "ACCEPTED",
    "N10": lambda r: r.claims.get("cue:Y") != "ACCEPTED",
    "N11": lambda r: r.claims.get("cue:X") != "ACCEPTED",
    "N18": lambda r: r.arg_rules == 0 or r.method != "04B-B6",
    "N19": lambda r: r.claims.get("do:a") == "UNDECIDED",
    "N21": lambda r: r.claims.get("do:INITIATE:k") == "REJECTED",
    "N22": lambda r: r.decisions["X"].status != "SUPPORTED",
}

# 사양 §24 28항목 → 사례(기존 재사용은 표시, 사례 수를 더하지 않음)
COVERAGE = {1: "N01·04 C27", 2: "N02", 3: "04 C19·04A CP03·DC03", 4: "N04", 5: "N05", 6: "N06", 7: "N07", 8: "증분 시나리오 INC-RETRACT-ONE",
            9: "증분 시나리오 INC-RETRACT-ALL", 10: "N09", 11: "N10", 12: "N11", 13: "N13·04 C13", 14: "공유 캐시 환자 혼입 시험", 15: "오래된 인덱스 시험",
            16: "오래된 캐시 시험", 17: "N17·04 C17", 18: "N18", 19: "N19·04 C18", 20: "경고 비교(compare.alerts)", 21: "N21", 22: "N22",
            23: "유지보수 A", 24: "변환 시험(모듈 순서)", 25: "변환 시험(규칙 순서)", 26: "변환 시험(깊이 relayout)", 27: "지원하지 않는 형식 시험",
            28: "PHASE A lab_defects A + 전파 시험"}


def random_graph(seed, n_mod=4, rules_per=12, density="medium", shared=0.2, cross=0.1, chain=0, cycle=False, exc_rate=0.1, contra_rate=0.1):
    """계산 알고리즘 시험용 추상 그래프. density: sparse/medium/dense = 규칙당 요구 원자 수 1/2/3 상한."""
    rnd = random.Random(seed)
    k = {"sparse": 1, "medium": 2, "dense": 3}[density]
    shared_atoms = [f"sh{i}" for i in range(6)]
    mods, evs = [], []
    concl_pool = []
    for i in range(n_mod):
        mid = f"M{i}"
        own = [f"{mid}_s{j}" for j in range(rules_per)]
        rules = []
        for j in range(rules_per):
            pool = own + (shared_atoms if rnd.random() < shared else []) + ([c for c in concl_pool if rnd.random() < cross] if concl_pool else [])
            prem = tuple(sorted(set(rnd.sample(pool, rnd.randint(1, min(k, len(pool)))))))
            prem = tuple(("-" + p) if rnd.random() < 0.1 else p for p in prem)
            cond = (rnd.choice(own),) if rnd.random() < 0.25 else ()
            exc = (rnd.choice(own + shared_atoms),) if rnd.random() < exc_rate else ()
            r_ = rnd.random()
            if r_ < contra_rate:
                concl = rnd.choice(["do:a", "-do:a", "do:b", "-do:b"])
            elif r_ < 0.5:
                concl = f"{mid}_m{rnd.randint(0, 4)}"
            else:
                concl = rnd.choice([f"cue:{mid}", f"weak:{mid}", f"sup:{mid}", f"do:x{rnd.randint(0, 3)}"])
            kind = "STRICT" if rnd.random() < 0.2 else "DEFEASIBLE"
            rules.append(R(f"r{j}", prem, concl, cond=cond, exc=exc, kind=kind))
            if not concl.startswith(("cue:", "weak:", "sup:", "do:", "-do:")):
                concl_pool.append(concl)
        for c in range(chain):
            rules.append(R(f"ch{c}", (f"{mid}_c{c}",) if c else (rnd.choice(own),), f"{mid}_c{c + 1}", kind="STRICT"))
        if chain:
            rules.append(R("chend", (f"{mid}_c{chain}",), "-do:a", kind="DEFEASIBLE"))
        if cycle:
            rules.append(R("cy1", (f"{mid}_m0",), f"{mid}_m1", kind="STRICT"))
            rules.append(R("cy2", (f"{mid}_m1",), f"{mid}_m0", kind="STRICT"))
        cons = [{"id": "K", "type": "MUTEX", "actions": ["do:a", "do:b"]}] if i == 0 else []
        mods.append(M(mid, mid, rules, cons=cons))
        for x in rnd.sample(own, max(1, rules_per // 3)):
            evs.append(E(f"{mid}_{x}", x, rnd.choice(["PRESENT", "PRESENT", "ABSENT", "PENDING"])))
    for x in rnd.sample(shared_atoms, 2):
        evs.append(E(f"e_{x}", x))
    return mods, REC(evs)
