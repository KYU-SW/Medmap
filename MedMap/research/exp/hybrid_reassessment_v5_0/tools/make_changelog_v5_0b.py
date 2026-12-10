"""change_log(JSON) → docs/V5_0B_CHANGELOG.md. 일괄 추가 필드는 건수만, 값 정정은 전후 전체."""
import json
from collections import Counter
from pathlib import Path
H = Path(__file__).resolve().parents[1]
J = json.loads((H / "knowledge/v5_0_evidence_candidates.json").read_text(encoding="utf-8"))
L = J["v5_0b"]["change_log"]
BULK = set(J["v5_0b"]["added_fields"]) | {"v5_0b_access_check"}
out = ["# v5-0B 변경 이력", "", f"기준 원본: `{J['v5_0b']['base']}`(v5-0 그대로 보관). 재생성: `tools/correct_v5_0b.py`(항상 원본에서 다시 적용).", "",
       f"- 전체 기록 {len(L)}건, 일괄 추가 필드 {sum(x['field'] in BULK and x['before'] == '<없던 필드>' for x in L)}건: " + str(dict(Counter(x['field'] for x in L if x['field'] in BULK)))]
out += ["", "## 값 정정·보강(기존 값 변경)", "| 대상 | 필드 | 이전 | 이후 | 사유 |", "|---|---|---|---|---|"]
for x in L:
    if not (x["field"] in BULK and x["before"] == "<없던 필드>"):
        f = lambda v: str(v).replace("|", "/").replace("\n", " ")[:260]  # noqa: E731
        out.append(f"| {x['target']} | {x['field']} | {f(x['before'])} | {f(x['after'])} | {x['reason']} |")
out += ["", "## 문서 국소 수정", "- `V5_0_EVIDENCE_REVIEW.md`: 미국 지침 2행(재시도·정정 공지), 심낭염 임상 양상 정의·Table 4 범위·등급과 방향 분리, MI 분류 대체의 범위, PERI5-03 위험 항목, §6 재검증 요약 추가",
        "- `V5_0_PE_RELATION_AUDIT.md`: v5-0B 재검증 표, 혈역학 안정성 정책 A/B/C 비교 추가",
        "- `V5_0_INTEGRATION_PLAN.md`: §7 K개 기준 스키마 설계, §8 구현 준비 상태 추가",
        "- `V5_0_CLINICAL_REVIEW_QUEUE.md`: CRQ-10 부분 해소, CRQ-15~17 추가",
        "- 신규: `tools/correct_v5_0b.py`, `tools/validate_v5_0b.py`, `tools/make_changelog_v5_0b.py`, `knowledge/v5_0b_validation.json`, `knowledge/archive_v5_0_original/`(원본 3파일)",
        "- 변경 없음: `tools/build_v5_0.py`, `tools/validate_v5_0.py`, `knowledge/v5_0_validation.json`(v5-0 기록으로 보존)", "",
        "## 사용자 지적 사항과 실제 파일 대조",
        "- 지적: 'v5-0 보고서에 추가 기준 0개 = Possible로 기록됨'",
        "- 실제: v5-0 문서·JSON 모두 '0개 = 가능성 낮음/배제(Unlikely/rejected)'로 기록돼 있었고, 'Possible' 오기는 없음(검색 확인). 대신 같은 항목의 실제 문제(지침 등급을 WEAKEN 후보로 변환, 임상 양상 정의 미확인)를 정정함"]
(H / "docs/V5_0B_CHANGELOG.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print(len(out))
