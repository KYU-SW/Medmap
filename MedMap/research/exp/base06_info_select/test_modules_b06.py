"""BASE-06 시험용 모듈(실제 의학 지식 아님 — 가설 경로 차단 시험 전용). BASE-05 에서 놓친 세 경로."""
from __future__ import annotations


def modules():
    from md04.model import module_from_dict
    S = {"id": "TEST", "location": "-"}
    return [module_from_dict({"module_id": "test_paths", "version": "0", "disease_concept": "MM:AKI", "rules": [
        # R1 직접: 가설 → 지지
        {"id": "P1", "kind": "DEFEASIBLE", "premises": ["hyp:MM:AKI"], "conclusion": "sup:TEST_DIRECT", "status": "ACTIVE", "source": S},
        # R2 혼합: 같은 상태를 근거(크레아티닌 결과 있음)와 가설이 함께 만든다 → 그 상태로 지지
        {"id": "P2E", "kind": "STRICT", "premises": ["scr_result_available"], "conclusion": "state:TZ", "status": "ACTIVE", "source": S},
        {"id": "P2H", "kind": "STRICT", "premises": ["hyp:MM:AKI"], "conclusion": "state:TZ", "status": "ACTIVE", "source": S},
        {"id": "P2S", "kind": "DEFEASIBLE", "premises": ["state:TZ"], "conclusion": "sup:TEST_MIXED", "status": "ACTIVE", "source": S},
        # R3 검토 권고 경유: 가설 → 검토 권고 → 지지
        {"id": "P3D", "kind": "DEFEASIBLE", "premises": ["hyp:MM:AKI"], "conclusion": "do:CONSIDER:test_review_b06", "status": "ACTIVE", "source": S},
        {"id": "P3S", "kind": "DEFEASIBLE", "premises": ["do:CONSIDER:test_review_b06"], "conclusion": "sup:TEST_VIA_REVIEW", "status": "ACTIVE", "source": S},
        # BASE-07A E4 혼합 검토 권고: TQ = 실제 근거(크레아티닌) 또는 CKD 가설, TX = AKI 가설로만. 두 상태가 함께 필요한 검토 권고 —
        # AKI 가설 + 실제 크레아티닌이면 TQ(근거)·TX(가설) 혼합으로 성립해야 함(근거 아님 표시)
        {"id": "P5E", "kind": "STRICT", "premises": ["scr_result_available"], "conclusion": "state:TQ", "status": "ACTIVE", "source": S},
        {"id": "P5H", "kind": "STRICT", "premises": ["hyp:MM:CKD"], "conclusion": "state:TQ", "status": "ACTIVE", "source": S},
        {"id": "P5X", "kind": "STRICT", "premises": ["hyp:MM:AKI"], "conclusion": "state:TX", "status": "ACTIVE", "source": S},
        {"id": "P5D", "kind": "DEFEASIBLE", "premises": ["state:TQ", "state:TX"], "conclusion": "do:CONSIDER:test_mixed_review_b07", "status": "ACTIVE", "source": S},
    ]})]
