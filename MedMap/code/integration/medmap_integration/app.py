"""제품 API(medmap.api.app) + 통합 endpoint. 원본 api.py 는 수정하지 않는다.

실행(시연): cd <worktree> && PYTHONPATH=integration MEDMAP_HANDOFF_CODES=1 \
  ~/ai_env/bin/python -m uvicorn medmap_integration.app:app --host 127.0.0.1 --port 8765 --no-proxy-headers
"""
from __future__ import annotations

from starlette.routing import Mount

from medmap.api import app
from .api_integration import router
from .api_cdss import router as cdss_router
from .api_visits import router as visits_router
from .api_relay import router as relay_router
from .api_link import router as link_router
from .api_jv85 import router as jv85_router
from .api_report import router as report_router

if not any(getattr(r, "path", "").startswith("/v1/integration/") for r in app.router.routes):
    app.include_router(router)
    app.include_router(cdss_router)          # BASE-08 연구용 기본 CDSS(플래그 MEDMAP_RESEARCH_CDSS=1)
    app.include_router(visits_router)        # 방문별 진료 기록(시연 파일 저장소, 합성 환자만)
    app.include_router(relay_router)         # 의사 화면 ↔ 환자 앱 메시지 중계(시연, 서버 메모리)
    app.include_router(link_router)          # 실제 환자 앱(친구 앱) 연결: 코드 짝짓기·토큰·진료 전 자료·치료 기간 기록
    app.include_router(jv85_router)          # 85회차 의료진 판단 검증(플래그 MEDMAP_RESEARCH_JV=1, 공통 코어 jv85 호출)
    app.include_router(report_router)        # 88회차 CT 판독문 → 급성 PE·CTPA 범주 제안(EXP-02 v3b)
    # 친구 환자 앱(다른 주소에서 뜸)이 부를 수 있게 허용 주소만 CORS 허용. 기본 = 로컬 개발 주소·Capacitor 앱.
    import os as _os
    from fastapi.middleware.cors import CORSMiddleware
    _origins = [o for o in _os.environ.get("MEDMAP_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,capacitor://localhost,http://localhost,https://localhost").split(",") if o]
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type", "X-MedMap-Link"])
    # MEDMAP_SERVE_WEB_DIST 의 "/" 정적 mount 가 먼저 있으면 새 경로를 가리므로 mount 를 뒤로 보낸다
    mounts = [r for r in app.router.routes if isinstance(r, Mount)]
    app.router.routes[:] = [r for r in app.router.routes if not isinstance(r, Mount)] + mounts

__all__ = ["app"]
