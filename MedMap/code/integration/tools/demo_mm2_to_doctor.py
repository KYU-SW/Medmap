"""시연: 팀 앱이 만든 합성 MM2 QR 글 → (PC) 12자리 번호로 열기 → 실행 중인 통합 서버로 의사 화면 요청.

사용: ~/ai_env/bin/python integration/tools/demo_mm2_to_doctor.py [http://127.0.0.1:8765] [사례 이름]
합성 벡터(integration/fixtures/mm2_vectors_synthetic.json)만 쓴다. 출력에는 증상 원문을 찍지 않는다.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

INTEGRATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(INTEGRATION))
sys.path.insert(0, str(INTEGRATION.parent))

from medmap_integration import mm2_schema as S  # noqa: E402
from medmap_integration import mm_crypto as C  # noqa: E402


def post(base: str, path: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main(base: str = "http://127.0.0.1:8765", case: str = "full_qr") -> None:
    vectors = json.loads((INTEGRATION / "fixtures" / "mm2_vectors_synthetic.json").read_text(encoding="utf-8"))
    sealed = vectors["cases"][case]["sealed"]
    kind, plain = C.open_any(sealed, vectors["number"])
    handoff = S.open_wire_json(plain, kind)
    print(f"1) QR 글 {len(sealed)}자 · 종류 {kind} · 기록 {len(handoff['records'])}개 · digest 확인 통과")
    status, blind = post(base, "/v1/integration/doctor/view-from-mm2", {"handoff": handoff, "working_diagnosis": {"state": "PENDING"}})
    print(f"2) 가설 입력 전 의사 화면 HTTP {status}: 후보={blind.get('doctor_view', {}).get('independent_assessment')}")
    if status != 200:
        print("   변환 차단:", blind)
        return
    conv = blind["conversion"]
    print(f"   변환: 매핑 {len(conv['mapped'])} · 보류 {len(conv['abstained'])} · 미매핑 {len(conv['unmapped_symptoms'])}"
          f" · 학습 조건 일치 {conv['session_shape']['model_context_match']}")
    wd = {"state": "ENTERED", "value": {"kind": "CATALOG", "code": "Acute COPD exacerbation / infection"}}
    status, view = post(base, "/v1/integration/doctor/view-from-mm2", {"handoff": handoff, "working_diagnosis": wd})
    dv = view["doctor_view"]
    print(f"3) 가설(COPD 악화) 입력 후 HTTP {status}: 후보 {[c['label_ko'] for c in dv['independent_assessment']['candidates']]}")
    print(f"   다음 정보: {dv['next_information']['status']} · 환자 요약 양성 {len(dv['patient_summary']['confirmed_positive'])}"
          f" · 음성 {len(dv['patient_summary']['confirmed_negative'])} · 모름 {len(dv['patient_summary']['unknown'])}")
    status, made = post(base, "/v1/integration/mm2/convert", {"handoff": handoff})
    status2, code = post(base, "/v1/handoff/codes", {"session": made["session"], "cache": []})
    print(f"4) 제품 8자리 인계 코드 발급 HTTP {status2} (유효 {code.get('expires_in_s')}초)")
    status3, claimed = post(base, "/v1/handoff/claim", {"code": code.get("code", "")})
    status4, again = post(base, "/v1/handoff/claim", {"code": code.get("code", "")})
    print(f"   첫 claim HTTP {status3}, 같은 코드 재사용 HTTP {status4}")


if __name__ == "__main__":
    main(*sys.argv[1:])
