"""정정·철회 반례(실행 전 고정, 2026-11-27). 추상 합성 — 의학 지식 아님.
각 사례: (id, 설명, 사건, 판단 시점(분), 개념, 기대 사실 값, 기대 사유 포함 문자열 또는 None)."""
from dataclasses import replace
import _paths  # noqa: F401
from mdtemp.scenarios_t import E, prov, t


def cases():
    x = E("x", "s")                                                           # 원 기록: 관측·가용 -30
    C = []
    a = lambda *v: C.append(v)  # noqa: E731
    c_fut = prov(E("c", "s", "ABSENT", m=60), supersedes="x")
    a("K01", "원 관측 과거·정정 기록 미래", [x, c_fut], 0, "s", "TRUE", None)
    a("K01b", "같은 사례 정정 가용 후", [x, c_fut], 60, "s", "FALSE", None)
    c_cat = prov(E("c", "s", "ABSENT", m=-10), supersedes="x", corrected_at=t(60))
    a("K02", "정정 기록 가용 과거·정정 시각(corrected_at) 미래", [x, c_cat], 0, "s", "TRUE", None)
    c_doc = prov(E("c", "s", "ABSENT", m=-10), supersedes="x", documented_at=t(30), corrected_at=t(10))
    a("K03", "정정 시각(+10)과 작성 시각(+30) 다름 — 판단 +20", [x, c_doc], 20, "s", "TRUE", None)
    a("K03b", "같은 사례 판단 +30", [x, c_doc], 30, "s", "FALSE", None)
    c1 = prov(E("c1", "s", "ABSENT", m=-20), supersedes="x")
    c2 = prov(E("c2", "s", "PRESENT", m=-10), supersedes="c1")
    a("K04", "여러 단계 정정(x→c1→c2, 모두 가용)", [x, c1, c2], 0, "s", "TRUE", None)
    c1n = prov(E("c1", "s", "ABSENT", m=-20), supersedes="x")
    c2n = prov(E("c2", "s", "ABSENT", m=-10), supersedes="c1")
    a("K04b", "여러 단계 정정(최종 ABSENT)", [x, c1n, c2n], 0, "s", "FALSE", None)
    a("K04d", "여러 단계 정정(사건 순서 역순 입력)", [c2, x, c1], 0, "s", "TRUE", None)
    a("K04e", "여러 단계 정정(최종 ABSENT, 역순)", [c2n, c1n, x], 0, "s", "FALSE", None)
    c2f = prov(E("c2", "s", "PRESENT", m=60), supersedes="c1")
    a("K04c", "여러 단계 정정(2단계는 미래)", [x, c1n, c2f], 0, "s", "FALSE", None)
    cr = prov(E("c", "s", "ABSENT", m=-20), supersedes="x", retracted="true", retracted_at=t(-5))
    a("K05", "정정 뒤 정정 기록 철회(원 기록 상태 불명)", [x, cr], 0, "s", "UNKNOWN", "CORRECTION_RETRACTED")
    crf = prov(E("c", "s", "ABSENT", m=-20), supersedes="x", retracted="true", retracted_at=t(60))
    a("K05b", "정정 기록 철회가 미래", [x, crf], 0, "s", "FALSE", None)
    c_b = prov(E("c", "s", "ABSENT", m=0), supersedes="x")
    a("K06", "판단 시점 경계에서 정정 가용", [x, c_b], 0, "s", "FALSE", None)
    a("K06b", "경계 직전", [x, c_b], -1, "s", "TRUE", None)
    c_u = replace(prov(E("c", "s", "ABSENT"), supersedes="x"), available_at=None, observed_at=None)
    a("K07", "정정 시각 불명", [x, c_u], 0, "s", "UNKNOWN", "CORRECTION_TIME_UNCERTAIN")
    x_ip = prov(replace(x, status="ABSENT"), corrected_at=t(60))
    a("K08", "같은 사건 id 내용 수정(정정 시각 미래) — 판단 시점에는 이전 내용 존재·불명", [x_ip], 0, "s", "UNKNOWN", "PRIOR_VERSION_CONTENT_UNKNOWN")
    a("K08b", "같은 사건 id 내용 수정 후", [x_ip], 60, "s", "FALSE", None)
    return C
