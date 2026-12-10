# MedMap 제품 서버(의사 웹 + 통합 서버) — 연구용 시연, 합성 환자 전용. 빌드 전 stage_context.sh 로 .context 를 만든다.
# 1단계: 의사 웹(medmap-web) 빌드
FROM node:24-bookworm-slim AS web
WORKDIR /w/medmap-web
COPY medmap-web/package.json medmap-web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY medmap-web/ ./
RUN npx vite build

# 2단계: 서버
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements-docker.txt ./
RUN pip install -r requirements-docker.txt
COPY medmap ./medmap
COPY integration ./integration
COPY data ./data
COPY exp ./exp
COPY --from=web /w/medmap-web/dist ./medmap-web/dist
# 환자 기록은 볼륨(/data)에만. 컨테이너 안 임시 경로에는 저장하지 않는다.
ENV PYTHONPATH=/app/integration:/app \
    MEDMAP_DB_PATH=/data/medmap.sqlite3 \
    MEDMAP_VISIT_STORE=/data/store \
    MEDMAP_STORE_BACKEND=sqlite \
    MEDMAP_SERVE_WEB_DIST=/app/medmap-web/dist
RUN useradd -u 10001 -m medmap && mkdir -p /data && chown medmap /data
USER medmap
VOLUME ["/data"]
EXPOSE 8768
HEALTHCHECK --interval=15s --timeout=5s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8768/health',timeout=4)"
CMD ["python", "-m", "uvicorn", "medmap_integration.app:app", "--host", "0.0.0.0", "--port", "8768", "--no-proxy-headers"]
