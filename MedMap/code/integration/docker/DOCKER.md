# MedMap 제품 서버 — Docker 실행·백업·복원 (V9, 2026-12-04)

연구용 시연 · 합성 환자 전용 · 의사 로그인 없음(외부 공개 금지).

## 1. 무엇이 들어 있나
| 서비스 | 파일 | 내용 |
|---|---|---|
| server | `compose.yaml` | 의사 웹(#/consult, 빌드본) + 통합 서버(FastAPI, 8768) + SQLite |
| (선택) 엔진 | `compose.engine.yaml` | 연구 엔진(BASE-11) 폴더를 **읽기 전용**으로 붙임 |
| (선택) 환자 앱 웹 | `compose.patient-web.yaml` | 친구 환자 앱 웹 빌드(nginx, 8080) — 시연·개발용 |

- 환자 기록·메시지 = 이름 있는 볼륨 `medmap_product_data` 의 `/data/medmap.sqlite3` (컨테이너를 지워도 남음).
- 컨테이너 안 받아쓰기(음성 인식) 엔진은 넣지 않음 → 받아쓰기 API 는 연결 대기. 연구 엔진·GPU 환경은 바꾸지 않음.

## 2. 실행
```bash
cd <저장소>
cp .env.example .env                       # 필요하면 값 수정(포트·엔진·CORS)
bash integration/docker/stage_context.sh   # 빌드에 들어갈 파일만 모음(모델·근거 목록 링크를 실제 파일로)
docker compose up -d --build               # 의사 웹: http://127.0.0.1:8768/#/consult
docker compose ps                          # 상태(healthy)
docker compose logs -f server              # 로그
docker compose down                        # 끄기(기록은 볼륨에 남음)
```
- WSL 에서 Windows 의 Docker Desktop(`docker.exe`)을 쓸 때 셸 환경변수는 넘어가지 않는다 → `.env` 파일로 설정하거나 `WSLENV` 에 변수 이름을 넣는다.
- 기본 포트는 이 PC 에서만(`127.0.0.1`). 같은 와이파이 휴대폰 시험 때만 `.env` 에 `MEDMAP_BIND=0.0.0.0` + `MEDMAP_CORS_ORIGINS` 에 환자 앱 주소 추가(외부 인터넷 공개 금지, Windows 방화벽 허용은 관리자 권한 필요 — **이번 V9 에서는 하지 않음, 미검증**).

엔진 연결(선택):
```bash
MEDMAP_ENGINE_EXP_DIR=<연구 exp 폴더> MEDMAP_RESEARCH_CDSS=1 docker compose -f compose.yaml -f compose.engine.yaml up -d
```
환자 앱 웹(선택): `FRIEND_APP_DIR=<친구 앱 apps/web> docker compose -f compose.yaml -f compose.patient-web.yaml up -d --build` → http://127.0.0.1:8080

## 3. 백업
```bash
docker compose exec server python -m medmap_integration.dbtools backup --out /data/backups/medmap_$(date +%Y%m%d_%H%M).sqlite3
docker compose cp server:/data/backups/<파일> ./backups/      # PC 로 꺼내기(.sha256 도 같이)
```
켜진 채로 안전(sqlite 온라인 백업) · 무결성 검사 · SHA-256 기록. 같은 이름이 있으면 덮어쓰지 않음.

## 4. 복원
```bash
docker compose stop server
docker compose run --rm server python -m medmap_integration.dbtools restore --src /data/backups/<파일>
docker compose up -d
```
SHA-256·무결성 확인 → 지금 DB 는 `medmap.sqlite3.before-restore-<시각>` 으로 남기고 교체 → 메시지 번호 기준(epoch)을 새로 만들어 환자 앱·의사 화면이 처음부터 다시 받음.

## 5. 확인 결과(이 PC, 2026-12-04) — `integration/tools/v9_docker_check.sh`
시험용 볼륨 `medmap_v9check_data`·포트 18768 로 따로: 컨테이너 재시작 · 삭제 후 재생성 · 이미지 재빌드 · 강제 종료(kill) 후 재실행 · 볼륨 안 백업 · PC 로 꺼내기 · 복원 → **14/14 통과**(`integration/v9_results/docker_check.json`).
실제 PC 재부팅은 하지 않음(Docker Desktop·WSL 을 다시 켜면 병행 작업이 죽음) → **미검증**. `restart: unless-stopped` 로 Docker 가 다시 켜지면 서버도 다시 뜨게만 해 둠.
